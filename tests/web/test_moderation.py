# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import discord
import httpx
import pytest

from spellbot.web.api import moderation
from spellbot.web.api.moderation import guild_known
from tests.mocks.decoys import ANY
from tests.mocks.http import in_order, raising, serve_httpx

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping, Sequence

    from decoy import Decoy

    from tests.fixtures import Stub
    from tests.mocks.http import JSON


def guild_response(owner_id: str, roles: Sequence[Mapping[str, JSON]]) -> httpx.Response:
    return httpx.Response(200, json={"owner_id": owner_id, "roles": roles})


def member_response(role_ids: list[str], *, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code, json={"roles": role_ids})


def record_fetches(monkeypatch: pytest.MonkeyPatch, *, result: bool) -> list[tuple[int, int]]:
    """Answer `fetch_is_moderator` with `result`, recording each (viewer, guild) it's asked."""
    calls: list[tuple[int, int]] = []

    async def fetch(viewer_xid: int, guild_xid: int) -> bool:
        calls.append((viewer_xid, guild_xid))
        return result

    monkeypatch.setattr(moderation, "fetch_is_moderator", fetch)
    return calls


def known_guilds(monkeypatch: pytest.MonkeyPatch, *, known: bool) -> list[int]:
    """Answer `guild_known` with `known`, recording each guild it's asked about."""
    calls: list[int] = []

    async def fake_guild_known(guild_xid: int) -> bool:
        calls.append(guild_xid)
        return known

    monkeypatch.setattr(moderation, "guild_known", fake_guild_known)
    return calls


def rate_limited_response(retry_after: str | None) -> httpx.Response:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return httpx.Response(429, headers=headers, json={"message": "You are being rate limited."})


@pytest.fixture(autouse=True)
def reset_moderation_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    moderation.mod_cache.clear()
    moderation.mod_inflight.clear()
    moderation.guild_cache.clear()
    moderation.inaccessible_guilds.clear()
    moderation.discord_backoff.until = 0.0
    monkeypatch.setattr(moderation.settings, "BOT_TOKEN", "bot-token")
    monkeypatch.setattr(moderation.settings, "REDIS_URL", None)
    # Every guild is one SpellBot knows unless a test says otherwise.
    known_guilds(monkeypatch, known=True)


@pytest.mark.asyncio
class TestViewerIsModerator:
    async def test_returns_false_without_bot_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(moderation.settings, "BOT_TOKEN", None)
        assert await moderation.viewer_is_moderator(1, 100) is False

    async def test_bot_owner_moderates_every_guild(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The owner is not a member of the guild, yet OWNER_XID overrides everything
        # without any Discord API round-trip.
        monkeypatch.setattr(moderation.settings, "OWNER_XID", 42)
        requests = serve_httpx(monkeypatch, in_order())
        assert await moderation.viewer_is_moderator(42, 100) is True
        assert requests == []

    async def test_guild_owner_is_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        serve_httpx(monkeypatch, in_order(guild_response("1", []), member_response([])))
        assert await moderation.viewer_is_moderator(1, 100) is True

    async def test_administrator_permission_is_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        roles = [{"id": "500", "name": "Staff", "permissions": str(0x8)}]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))
        assert await moderation.viewer_is_moderator(1, 100) is True

    async def test_ban_members_permission_is_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        roles = [{"id": "500", "name": "Staff", "permissions": str(0x4)}]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))
        assert await moderation.viewer_is_moderator(1, 100) is True

    async def test_mod_prefix_role_is_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        roles = [{"id": "500", "name": "Moderator Team", "permissions": "0"}]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))
        assert await moderation.viewer_is_moderator(1, 100) is True

    async def test_plain_member_is_not_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        roles = [{"id": "500", "name": "Members", "permissions": "0"}]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))
        assert await moderation.viewer_is_moderator(1, 100) is False

    async def test_non_member_is_not_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        serve_httpx(
            monkeypatch,
            in_order(guild_response("2", []), member_response([], status_code=404)),
        )
        assert await moderation.viewer_is_moderator(1, 100) is False

    async def test_http_error_is_not_moderator(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        serve_httpx(monkeypatch, raising())
        assert await moderation.viewer_is_moderator(1, 100) is False

    async def test_result_is_cached(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        requests = serve_httpx(monkeypatch, in_order(guild_response("1", []), member_response([])))
        assert await moderation.viewer_is_moderator(1, 100) is True
        # A second call for the same viewer/guild must not hit the REST API again.
        assert await moderation.viewer_is_moderator(1, 100) is True
        assert len(requests) == 2

    async def test_role_not_held_by_member_is_skipped(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The guild has an admin role, but the member does not hold it, so it must be
        # skipped and the member is not a moderator. The guild also defines the role the
        # member does hold, as Discord always returns every role it knows about.
        roles = [
            {"id": "999", "name": "Admins", "permissions": str(0x8)},
            {"id": "500", "name": "Members", "permissions": str(0)},
        ]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))
        assert await moderation.viewer_is_moderator(1, 100) is False

    async def test_unparsable_permissions_default_to_zero(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # A role whose permissions value is not coercible to int must not raise; it
        # contributes no permissions, so a plainly-named role is not a moderator.
        roles = [{"id": "500", "name": "Members", "permissions": None}]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))
        assert await moderation.viewer_is_moderator(1, 100) is False


class TestModerationCache:
    def test_expired_entry_is_evicted(self, decoy: Decoy, stub: Stub) -> None:
        clock = stub(moderation.time, "monotonic")
        decoy.when(clock()).then_return(0.0)
        key = (1, 100)
        moderation.cache_put(key, result=True)
        assert moderation.cache_get(key) is True
        # Advance past the TTL: the entry expires, is dropped, and reads as a miss.
        decoy.when(clock()).then_return(moderation.MOD_CACHE_TTL_S + 1.0)
        assert moderation.cache_get(key) is None
        assert key not in moderation.mod_cache


@pytest.mark.asyncio
class TestModeratorResolutionIsShared:
    """One Discord round-trip per viewer and guild, however many requests arrive at once."""

    async def test_concurrent_lookups_share_one_fetch(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        started = 0

        async def slow_fetch(viewer_xid: int, guild_xid: int) -> bool:
            nonlocal started
            started += 1
            await asyncio.sleep(0)
            return True

        monkeypatch.setattr(moderation, "fetch_is_moderator", slow_fetch)

        results = await asyncio.gather(*(moderation.viewer_is_moderator(7, 100) for _ in range(8)))

        assert results == [True] * 8
        assert started == 1

    async def test_inflight_entry_is_released(self, decoy: Decoy, stub: Stub) -> None:
        fetch_is_moderator_fake = stub(moderation, "fetch_is_moderator")
        decoy.when(await fetch_is_moderator_fake(ANY, ANY), ignore_extra_args=True).then_return(
            True
        )

        await moderation.viewer_is_moderator(8, 100)

        assert moderation.mod_inflight == {}

    async def test_inflight_entry_is_released_on_failure(self, decoy: Decoy, stub: Stub) -> None:
        fetch_is_moderator_fake = stub(moderation, "fetch_is_moderator")
        decoy.when(await fetch_is_moderator_fake(ANY, ANY), ignore_extra_args=True).then_raise(
            RuntimeError("boom")
        )

        with pytest.raises(RuntimeError):
            await moderation.viewer_is_moderator(9, 100)

        assert moderation.mod_inflight == {}

    async def test_second_call_uses_the_cache_not_a_new_fetch(
        self,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        calls = record_fetches(monkeypatch, result=True)

        assert await moderation.viewer_is_moderator(10, 100) is True
        assert await moderation.viewer_is_moderator(10, 100) is True

        assert calls == [(10, 100)]


@pytest.mark.asyncio
class TestUnresolvableModeratorStatus:
    """A Discord blip denies the request but must not be remembered as a denial."""

    async def test_unreachable_discord_denies_without_caching(
        self,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        fetch = stub(moderation, "fetch_is_moderator")
        decoy.when(await fetch(ANY, ANY)).then_return(None)

        assert await moderation.viewer_is_moderator(11, 100) is False
        assert (11, 100) not in moderation.mod_cache

    async def test_recovers_on_the_next_request(
        self,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        fetch = stub(moderation, "fetch_is_moderator")
        decoy.when(await fetch(ANY, ANY)).then_return(None, True)

        assert await moderation.viewer_is_moderator(12, 100) is False
        assert await moderation.viewer_is_moderator(12, 100) is True

    async def test_http_error_resolves_to_unknown(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        serve_httpx(monkeypatch, raising())

        assert await moderation.fetch_is_moderator(13, 100) is None

    async def test_a_real_non_moderator_is_still_cached(
        self,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        calls = record_fetches(monkeypatch, result=False)

        assert await moderation.viewer_is_moderator(14, 100) is False
        assert await moderation.viewer_is_moderator(14, 100) is False

        assert calls == [(14, 100)]


@pytest.mark.asyncio
class TestGuildRolesCache:
    """Role definitions are shared between viewers, so they are fetched once per guild."""

    async def test_second_viewer_reuses_the_cached_guild(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        roles = [{"id": "500", "name": "Staff", "permissions": str(0x8)}]
        requests = serve_httpx(
            monkeypatch,
            in_order(
                guild_response("2", roles),
                member_response(["500"]),
                member_response(["500"]),  # only the member half is fetched again
            ),
        )

        assert await moderation.viewer_is_moderator(1, 100) is True
        assert await moderation.viewer_is_moderator(2, 100) is True

        assert len(requests) == 3

    async def test_expired_guild_entry_is_refetched(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        roles = [{"id": "500", "name": "Staff", "permissions": str(0x8)}]
        moderation.guild_cache[100] = ({"owner_id": "2", "roles": []}, time.monotonic() - 1)
        serve_httpx(monkeypatch, in_order(guild_response("2", roles), member_response(["500"])))

        assert await moderation.viewer_is_moderator(1, 100) is True

    async def test_guild_cache_get_returns_none_when_absent(self) -> None:
        assert moderation.guild_cache_get(12345) is None

    async def test_expired_entry_is_evicted(self) -> None:
        moderation.guild_cache[777] = ({"owner_id": "1", "roles": []}, time.monotonic() - 1)
        assert moderation.guild_cache_get(777) is None
        assert 777 not in moderation.guild_cache


class TestRolesAreStale:
    """A role id we can not name means the snapshot predates it."""

    def test_known_roles_are_not_stale(self) -> None:
        guild = {"roles": [{"id": "1"}, {"id": "2"}]}
        assert moderation.roles_are_stale(guild, {"1", "2"}) is False

    def test_no_roles_held_is_not_stale(self) -> None:
        assert moderation.roles_are_stale({"roles": []}, set()) is False

    def test_unknown_role_is_stale(self) -> None:
        assert moderation.roles_are_stale({"roles": [{"id": "1"}]}, {"1", "9"}) is True


@pytest.mark.asyncio
class TestNewRoleIsPickedUpImmediately:
    """The long TTL must not delay a brand new Moderator role."""

    async def test_unknown_role_triggers_a_refetch(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The cached snapshot predates the role the viewer was just given, so a stale
        # cache would deny them for the whole TTL. The refetch sees the new role instead.
        moderation.guild_cache_put(100, {"owner_id": "2", "roles": []})
        fresh = [{"id": "500", "name": "Moderator Team", "permissions": str(0)}]
        serve_httpx(monkeypatch, in_order(member_response(["500"]), guild_response("2", fresh)))

        assert await moderation.viewer_is_moderator(1, 100) is True

    async def test_refetch_replaces_the_cached_guild(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        moderation.guild_cache_put(100, {"owner_id": "2", "roles": []})
        fresh = [{"id": "500", "name": "Moderator Team", "permissions": str(0)}]
        serve_httpx(monkeypatch, in_order(member_response(["500"]), guild_response("2", fresh)))

        await moderation.viewer_is_moderator(1, 100)

        cached = moderation.guild_cache_get(100)
        assert cached is not None
        assert cached["roles"] == fresh


@pytest.mark.asyncio
class TestUnknownGuilds:
    """Discord is never asked about a guild SpellBot has no record of."""

    async def test_unknown_guild_is_denied_without_asking_discord(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        known_guilds(monkeypatch, known=False)
        requests = serve_httpx(monkeypatch, in_order())

        assert await moderation.viewer_is_moderator(1, 100) is False

        assert requests == []

    async def test_unknown_guild_denial_is_not_cached(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The guild id comes from the URL, so caching made-up ones would grow without bound.
        known_guilds(monkeypatch, known=False)

        await moderation.viewer_is_moderator(1, 100)

        assert moderation.mod_cache == {}

    async def test_cached_result_skips_the_guild_check(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        moderation.cache_put((1, 100), result=True)
        calls = known_guilds(monkeypatch, known=False)

        assert await moderation.viewer_is_moderator(1, 100) is True
        assert calls == []


@pytest.mark.asyncio
class TestGuildKnown:
    async def test_reuses_open_session(self, decoy: Decoy, stub: Stub) -> None:
        is_set_fake = stub(moderation.DatabaseSession, "is_set")
        decoy.when(is_set_fake(), ignore_extra_args=True).then_return(True)
        manager = stub(moderation, "db_session_manager")
        guild_exists = stub(moderation.services.plays, "guild_exists")
        decoy.when(await guild_exists(ANY), ignore_extra_args=True).then_return(True)

        assert await guild_known(100) is True

        decoy.verify(await guild_exists(100), times=1)
        decoy.verify(manager(), times=0, ignore_extra_args=True)

    async def test_opens_session_when_none(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        is_set_fake = stub(moderation.DatabaseSession, "is_set")
        decoy.when(is_set_fake()).then_return(False)
        opened: list[bool] = []

        @asynccontextmanager
        async def session_manager() -> AsyncGenerator[None]:
            opened.append(True)
            yield

        monkeypatch.setattr(moderation, "db_session_manager", session_manager)
        guild_exists = stub(moderation.services.plays, "guild_exists")
        decoy.when(await guild_exists(100)).then_return(False)

        assert await guild_known(100) is False
        assert opened == [True]


@pytest.mark.asyncio
class TestInaccessibleGuilds:
    """A guild the bot can't see is asked about once, not once per request."""

    @pytest.mark.parametrize("status_code", [403, 404])
    async def test_inaccessible_guild_is_not_a_moderator(
        self,
        status_code: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        serve_httpx(monkeypatch, in_order(httpx.Response(status_code, json={})))

        assert await moderation.fetch_is_moderator(1, 100) is False
        assert moderation.guild_inaccessible(100) is True

    async def test_other_viewers_do_not_ask_again(self, monkeypatch: pytest.MonkeyPatch) -> None:
        requests = serve_httpx(monkeypatch, in_order(httpx.Response(403, json={})))

        assert await moderation.viewer_is_moderator(1, 100) is False
        assert await moderation.viewer_is_moderator(2, 100) is False
        assert await moderation.viewer_is_moderator(3, 100) is False

        assert len(requests) == 1

    async def test_inaccessible_entry_expires(self) -> None:
        moderation.inaccessible_guilds[100] = time.monotonic() - 1

        assert moderation.guild_inaccessible(100) is False
        assert 100 not in moderation.inaccessible_guilds

    async def test_unrecorded_guild_is_accessible(self) -> None:
        assert moderation.guild_inaccessible(100) is False

    async def test_losing_access_during_a_role_refetch(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The viewer holds a role the cached snapshot doesn't know, and when the guild is
        # fetched again the bot has been removed from it.
        moderation.guild_cache_put(100, {"owner_id": "2", "roles": []})
        serve_httpx(monkeypatch, in_order(member_response(["500"]), httpx.Response(403, json={})))

        assert await moderation.fetch_is_moderator(1, 100) is False
        assert moderation.guild_inaccessible(100) is True


@pytest.mark.asyncio
class TestDiscordBackoff:
    """A 429 counts toward Discord's ban threshold, so stop asking until told to resume."""

    async def test_rate_limited_guild_fetch_backs_off(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        clock = stub(moderation.time, "monotonic")
        decoy.when(clock()).then_return(1000.0)
        serve_httpx(monkeypatch, in_order(rate_limited_response("2.5")))

        assert await moderation.fetch_is_moderator(1, 100) is None
        assert moderation.discord_backoff.until == 1002.5

    async def test_rate_limited_member_fetch_backs_off(
        self,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        clock = stub(moderation.time, "monotonic")
        decoy.when(clock()).then_return(1000.0)
        serve_httpx(monkeypatch, in_order(guild_response("2", []), rate_limited_response("3")))

        assert await moderation.fetch_is_moderator(1, 100) is None
        assert moderation.discord_backoff.until == 1003.0

    @pytest.mark.parametrize("retry_after", [None, "soon"])
    async def test_unusable_retry_after_uses_the_default(
        self,
        retry_after: str | None,
        decoy: Decoy,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        clock = stub(moderation.time, "monotonic")
        decoy.when(clock()).then_return(1000.0)
        serve_httpx(monkeypatch, in_order(rate_limited_response(retry_after)))

        await moderation.fetch_is_moderator(1, 100)

        assert moderation.discord_backoff.until == 1000.0 + moderation.DEFAULT_RETRY_AFTER_S

    async def test_nothing_is_asked_while_backing_off(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        moderation.discord_backoff.until = time.monotonic() + 60
        requests = serve_httpx(monkeypatch, in_order())

        assert await moderation.viewer_is_moderator(1, 100) is False

        assert requests == []
        assert moderation.mod_cache == {}  # a back-off is not a verdict


@pytest.mark.asyncio
class TestPerViewerRateLimit:
    async def test_over_the_limit_is_not_asked(self, monkeypatch: pytest.MonkeyPatch) -> None:
        keys: list[str] = []

        async def over_rate_limit(key: str) -> bool:
            keys.append(key)
            return True

        monkeypatch.setattr(moderation, "over_rate_limit", over_rate_limit)
        requests = serve_httpx(monkeypatch, in_order())

        assert await moderation.viewer_is_moderator(1, 100) is False

        assert keys == ["moderator_lookup:1"]
        assert requests == []
        assert moderation.mod_cache == {}

    async def test_cached_results_do_not_count(self, monkeypatch: pytest.MonkeyPatch) -> None:
        keys: list[str] = []

        async def over_rate_limit(key: str) -> bool:
            keys.append(key)
            return False

        monkeypatch.setattr(moderation, "over_rate_limit", over_rate_limit)
        serve_httpx(monkeypatch, in_order(guild_response("1", []), member_response([])))

        assert await moderation.viewer_is_moderator(1, 100) is True
        assert await moderation.viewer_is_moderator(1, 100) is True

        assert keys == ["moderator_lookup:1"]


@pytest.mark.asyncio
class TestAwardRoleIsPrivileged:
    ADMIN = str(discord.Permissions.administrator.flag)

    async def test_spellbot_role_name_needs_no_lookup(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        requests = serve_httpx(monkeypatch, in_order())
        assert await moderation.award_role_is_privileged(100, "Moderator (trial)")
        assert requests == []

    async def test_role_with_moderator_permissions(self, monkeypatch: pytest.MonkeyPatch) -> None:
        roles = [{"id": "500", "name": "Admin", "permissions": self.ADMIN}]
        serve_httpx(monkeypatch, in_order(guild_response("2", roles)))
        assert await moderation.award_role_is_privileged(100, "Admin")

    async def test_ordinary_role(self, monkeypatch: pytest.MonkeyPatch) -> None:
        moderation.guild_cache_put(
            100,
            {
                "owner_id": "2",
                "roles": [
                    {"id": "500", "name": "Admin", "permissions": self.ADMIN},
                    {"id": "501", "name": "Veteran", "permissions": "0"},
                    {"id": "502", "name": "Odd", "permissions": "not a number"},
                ],
            },
        )
        assert not await moderation.award_role_is_privileged(100, "Veteran")
        assert not await moderation.award_role_is_privileged(100, "Odd")
        assert not await moderation.award_role_is_privileged(100, "Missing")

    async def test_without_a_bot_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(moderation.settings, "BOT_TOKEN", None)
        assert not await moderation.award_role_is_privileged(100, "Admin")

    async def test_inaccessible_guild(self, monkeypatch: pytest.MonkeyPatch) -> None:
        moderation.inaccessible_guilds[100] = time.monotonic() + 60
        assert not await moderation.award_role_is_privileged(100, "Admin")

    async def test_while_discord_is_rate_limiting(self) -> None:
        moderation.discord_backoff.until = time.monotonic() + 60
        assert not await moderation.award_role_is_privileged(100, "Admin")

    async def test_guild_the_bot_cannot_see(self, monkeypatch: pytest.MonkeyPatch) -> None:
        serve_httpx(monkeypatch, in_order(httpx.Response(403, json={})))
        assert not await moderation.award_role_is_privileged(100, "Admin")

    async def test_discord_unreachable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        serve_httpx(monkeypatch, raising())
        assert not await moderation.award_role_is_privileged(100, "Admin")
