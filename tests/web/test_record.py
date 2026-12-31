# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import csv
import io
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from aiohttp import ClientPayloadError, http_writer, web
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import func, select

from spellbot.database import DatabaseSession
from spellbot.enums import GameBracket, GameFormat
from spellbot.models import Block, Channel, GameStatus, Guild, GuildAward, User
from spellbot.web import tools
from spellbot.web.api import record, viewer_auth
from tests.mocks import decoys
from tests.mocks.decoys import ANY
from tests.mocks.redis import FakeRedis, serve_redis

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from aiohttp.abc import AbstractStreamWriter
    from aiohttp.client import ClientSession
    from decoy import Decoy
    from freezegun.api import FrozenDateTimeFactory
    from syrupy.assertion import SnapshotAssertion

    from tests.fixtures import Factories, Stub

pytestmark = pytest.mark.use_db

GAME_LINK = "https://convoke.games/join/secret"
# Both export headers put the game's join link in the ninth column.
LINK_COLUMN = 8


def linked_game(factories: Factories, *, player_xid: int, show_links: bool) -> int:
    """Create a started game with a join link in guild 201 / channel 301; return its player."""
    user = factories.user.create(xid=player_xid, name="player")
    guild = factories.guild.create(xid=201, name="guild", show_links=show_links)
    channel = factories.channel.create(xid=301, name="channel", guild=guild)
    game = factories.game.create(
        seats=2,
        status=GameStatus.STARTED.value,
        guild=guild,
        channel=channel,
        game_link=GAME_LINK,
    )
    factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
    factories.play.create(game_id=game.id, user_xid=user.xid)
    return user.xid


async def export_rows(client: ClientSession, path: str) -> list[list[str]]:
    """Download a CSV export and parse it into rows, the header first."""
    resp = await client.get(path)
    assert resp.status == 200
    return list(csv.reader(io.StringIO((await resp.read()).decode("utf-8"))))


@pytest.mark.asyncio
class TestWebRecord:
    async def test_user_record(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user:1")
        user2 = factories.user.create(xid=102, name="user@2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game1 = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game1, message_xid=901)
        game2 = factories.game.create(
            id=2,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.STANDARD.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game2, message_xid=902)
        game3 = factories.game.create(
            id=3,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.LEGACY.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game3, message_xid=903)
        factories.play.create(game_id=game1.id, user_xid=user1.xid)
        factories.play.create(game_id=game1.id, user_xid=user2.xid)
        factories.play.create(game_id=game2.id, user_xid=user1.xid)
        factories.play.create(game_id=game2.id, user_xid=user2.xid)
        factories.play.create(game_id=game3.id, user_xid=user1.xid)
        factories.play.create(game_id=game3.id, user_xid=user2.xid)

        resp = await client.get(f"/u/{user1.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_user_record_with_cookies(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user:1")
        user2 = factories.user.create(xid=102, name="user@2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game1 = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game1, message_xid=901)
        game2 = factories.game.create(
            id=2,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.STANDARD.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game2, message_xid=902)
        game3 = factories.game.create(
            id=3,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.LEGACY.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game3, message_xid=903)
        factories.play.create(game_id=game1.id, user_xid=user1.xid)
        factories.play.create(game_id=game1.id, user_xid=user2.xid)
        factories.play.create(game_id=game2.id, user_xid=user1.xid)
        factories.play.create(game_id=game2.id, user_xid=user2.xid)
        factories.play.create(game_id=game3.id, user_xid=user1.xid)
        factories.play.create(game_id=game3.id, user_xid=user2.xid)

        resp = await client.get(
            f"/u/{user1.xid}",
            cookies={
                "timezone_offset": "480",
                "timezone_name": "America/Los_Angeles",
            },
        )
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_user_record_link_column_only_for_owner(
        self,
        client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user.xid)

        # Anonymous visitors must not see the link column.
        resp = await client.get(f"/u/{user.xid}")
        assert resp.status == 200
        assert "https://example.com/play/abc" not in await resp.text()

        # A different logged-in viewer must not see another user's links either.
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (999, "stranger")
        )
        resp = await client.get(f"/u/{user.xid}")
        assert resp.status == 200
        assert "https://example.com/play/abc" not in await resp.text()

        # The profile owner sees the link column.
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (user.xid, "user")
        )
        resp = await client.get(f"/u/{user.xid}")
        assert resp.status == 200
        assert "https://example.com/play/abc" in await resp.text()

    async def test_channel_record_never_shows_link_column(
        self,
        client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user.xid)

        # Even a logged-in moderator must never see the link column on a channel page.
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (user.xid, "user")
        )
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(True)
        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}")
        assert resp.status == 200
        assert "https://example.com/play/abc" not in await resp.text()

    async def test_user_record_no_plays(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
    ) -> None:
        user = factories.user.create(xid=101, name="user")

        resp = await client.get(f"/u/{user.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_channel_record(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user1")
        user2 = factories.user.create(xid=102, name="user2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game1 = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game1, message_xid=901)
        game2 = factories.game.create(
            id=2,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.STANDARD.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game2, message_xid=902)
        game3 = factories.game.create(
            id=3,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.LEGACY.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game3, message_xid=903)
        factories.play.create(game_id=game1.id, user_xid=user1.xid)
        factories.play.create(game_id=game1.id, user_xid=user2.xid)
        factories.play.create(game_id=game2.id, user_xid=user1.xid)
        factories.play.create(game_id=game2.id, user_xid=user2.xid)
        factories.play.create(game_id=game3.id, user_xid=user1.xid)
        factories.play.create(game_id=game3.id, user_xid=user2.xid)

        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_channel_record_with_cookies(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user1")
        user2 = factories.user.create(xid=102, name="user2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game1 = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game1, message_xid=901)
        game2 = factories.game.create(
            id=2,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.STANDARD.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game2, message_xid=902)
        game3 = factories.game.create(
            id=3,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.LEGACY.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game3, message_xid=903)
        factories.play.create(game_id=game1.id, user_xid=user1.xid)
        factories.play.create(game_id=game1.id, user_xid=user2.xid)
        factories.play.create(game_id=game2.id, user_xid=user1.xid)
        factories.play.create(game_id=game2.id, user_xid=user2.xid)
        factories.play.create(game_id=game3.id, user_xid=user1.xid)
        factories.play.create(game_id=game3.id, user_xid=user2.xid)

        resp = await client.get(
            f"/g/{guild.xid}/c/{channel.xid}",
            cookies={
                "timezone_offset": "480",
                "timezone_name": "America/Los_Angeles",
            },
        )
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_channel_record_with_invalid_cookies(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user1")
        user2 = factories.user.create(xid=102, name="user2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game1 = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game1, message_xid=901)
        game2 = factories.game.create(
            id=2,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.STANDARD.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game2, message_xid=902)
        game3 = factories.game.create(
            id=3,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.LEGACY.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game3, message_xid=903)
        factories.play.create(game_id=game1.id, user_xid=user1.xid)
        factories.play.create(game_id=game1.id, user_xid=user2.xid)
        factories.play.create(game_id=game2.id, user_xid=user1.xid)
        factories.play.create(game_id=game2.id, user_xid=user2.xid)
        factories.play.create(game_id=game3.id, user_xid=user1.xid)
        factories.play.create(game_id=game3.id, user_xid=user2.xid)

        resp = await client.get(
            f"/g/{guild.xid}/c/{channel.xid}",
            cookies={
                "timezone_offset": "BOGUS",
                "timezone_name": "America/Los_Angeles",
            },
        )
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_channel_record_no_plays(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=101, name="channel", guild=guild)

        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_user_record_invalid_ids(self, client: ClientSession) -> None:
        resp = await client.get("/u/xyz")
        assert resp.status == 404

    async def test_channel_record_invalid_ids(self, client: ClientSession) -> None:
        resp = await client.get("/g/abc/c/xyz")
        assert resp.status == 404

    async def test_user_record_missing_user(
        self,
        client: ClientSession,
    ) -> None:
        resp = await client.get("/u/404")
        assert resp.status == 404

    async def test_channel_record_missing_guild(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        resp = await client.get(f"/g/404/c/{channel.xid}")
        assert resp.status == 404

    async def test_channel_record_missing_channel(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        resp = await client.get(f"/g/{guild.xid}/c/404")
        assert resp.status == 404


@pytest.mark.asyncio
class TestWebRecordFilters:
    """Tests for the filter and sort query parameters on the record listing pages."""

    @staticmethod
    def seed_channel(factories: Factories) -> tuple[int, int, list[int]]:
        guild = factories.guild.create(xid=701, name="filter-guild")
        channel = factories.channel.create(xid=801, name="filter-channel", guild=guild)
        users = [
            factories.user.create(xid=601, name="alice"),
            factories.user.create(xid=602, name="bob"),
        ]
        game_ids: list[int] = []
        cases: list[tuple[int, int, int, datetime]] = [
            (11, GameFormat.MODERN.value, GameBracket.NONE.value, datetime(2024, 1, 1, tzinfo=UTC)),
            (
                12,
                GameFormat.LEGACY.value,
                GameBracket.BRACKET_1.value,
                datetime(2024, 2, 1, tzinfo=UTC),
            ),
            (
                13,
                GameFormat.MODERN.value,
                GameBracket.BRACKET_2.value,
                datetime(2024, 3, 1, tzinfo=UTC),
            ),
        ]
        for gid, fmt, brk, when in cases:
            g = factories.game.create(
                id=gid,
                seats=2,
                status=GameStatus.STARTED.value,
                format=fmt,
                bracket=brk,
                guild=guild,
                channel=channel,
                created_at=when,
                updated_at=when,
            )
            factories.post.create(guild=guild, channel=channel, game=g, message_xid=9000 + gid)
            for u in users:
                factories.play.create(game_id=g.id, user_xid=u.xid)
            game_ids.append(gid)
        return guild.xid, channel.xid, game_ids

    async def test_channel_filter_by_format(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(f"/g/{guild_xid}/c/{channel_xid}?formats={GameFormat.MODERN.value}")
        assert resp.status == 200
        text = await resp.text()
        assert "SB#11" in text
        assert "SB#13" in text
        assert "SB#12" not in text
        assert "(2 matching)" in text

    async def test_channel_filter_by_multi_bracket(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(
            f"/g/{guild_xid}/c/{channel_xid}"
            f"?brackets={GameBracket.BRACKET_1.value}&brackets={GameBracket.BRACKET_2.value}",
        )
        assert resp.status == 200
        text = await resp.text()
        assert "SB#11" not in text
        assert "SB#12" in text
        assert "SB#13" in text
        assert "(2 matching)" in text

    async def test_channel_filter_by_date_range_with_tz(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        # Viewer at UTC-8 (offset=480) requesting Feb 1, 2024 in local time should still
        # match the game recorded at 2024-02-01T00:00:00Z because Feb 1 local starts
        # at 2024-02-01T08:00:00Z and the previous local day window includes that game.
        resp = await client.get(
            f"/g/{guild_xid}/c/{channel_xid}?from=2024-01-31&to=2024-01-31",
            cookies={"timezone_offset": "480", "timezone_name": "America/Los_Angeles"},
        )
        assert resp.status == 200
        text = await resp.text()
        assert "(1 matching)" in text
        assert "SB#12" in text
        assert "SB#11" not in text
        assert "SB#13" not in text

    async def test_channel_sort_ascending_by_id(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(f"/g/{guild_xid}/c/{channel_xid}?sort=id&dir=asc")
        assert resp.status == 200
        text = await resp.text()
        i11 = text.index("SB#11")
        i12 = text.index("SB#12")
        i13 = text.index("SB#13")
        assert i11 < i12 < i13
        # The current sort column header should carry the up-arrow indicator.
        assert 'href="?sort=id&amp;dir=desc">Game<span class="arrow">&#9650;' in text

    async def test_channel_invalid_sort_falls_back(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(f"/g/{guild_xid}/c/{channel_xid}?sort=evil;DROP&dir=sideways")
        assert resp.status == 200
        text = await resp.text()
        # Default sort is updated_at desc; SB#13 (latest) should appear before SB#11.
        assert text.index("SB#13") < text.index("SB#11")

    async def test_channel_filter_by_player_name(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(f"/g/{guild_xid}/c/{channel_xid}?with_player=alice")
        assert resp.status == 200
        text = await resp.text()
        assert "(3 matching)" in text

    async def test_channel_filter_by_unknown_player_xid(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(f"/g/{guild_xid}/c/{channel_xid}?with_player=999999")
        assert resp.status == 200
        text = await resp.text()
        assert "(0 matching)" in text
        assert "No games found" in text

    async def test_user_filter_by_guild_name(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_a = factories.guild.create(xid=711, name="alpha-guild")
        guild_b = factories.guild.create(xid=712, name="beta-guild")
        chan_a = factories.channel.create(xid=811, name="ca", guild=guild_a)
        chan_b = factories.channel.create(xid=812, name="cb", guild=guild_b)
        user = factories.user.create(xid=611, name="solo")
        now = datetime(2024, 5, 5, tzinfo=UTC)
        ga = factories.game.create(
            id=21,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild_a,
            channel=chan_a,
            created_at=now,
            updated_at=now,
        )
        gb = factories.game.create(
            id=22,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild_b,
            channel=chan_b,
            created_at=now + timedelta(minutes=1),
            updated_at=now + timedelta(minutes=1),
        )
        factories.post.create(guild=guild_a, channel=chan_a, game=ga, message_xid=9101)
        factories.post.create(guild=guild_b, channel=chan_b, game=gb, message_xid=9102)
        factories.play.create(game_id=ga.id, user_xid=user.xid)
        factories.play.create(game_id=gb.id, user_xid=user.xid)

        resp = await client.get(f"/u/{user.xid}?guild=alpha")
        assert resp.status == 200
        text = await resp.text()
        assert "(1 matching)" in text
        assert "SB#21" in text
        assert "SB#22" not in text

        resp = await client.get(f"/u/{user.xid}?guild={guild_b.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert "(1 matching)" in text
        assert "SB#22" in text
        assert "SB#21" not in text

    async def test_pagination_qs_preserves_filters(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        resp = await client.get(
            f"/g/{guild_xid}/c/{channel_xid}?formats={GameFormat.MODERN.value}&sort=id&dir=asc",
        )
        assert resp.status == 200
        text = await resp.text()
        # The export and (when present) navigation links must carry the filters.
        assert f"export.csv?formats={GameFormat.MODERN.value}" in text
        assert "sort=id" in text
        assert "dir=asc" in text

    async def test_filter_tolerates_empty_and_invalid_tokens(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        # Empty tokens between commas and a non-integer token must be ignored
        # without rejecting the request. An invalid `from` date is also dropped.
        resp = await client.get(
            f"/g/{guild_xid}/c/{channel_xid}"
            f"?formats=,{GameFormat.MODERN.value},,abc,&from=not-a-date",
        )
        assert resp.status == 200
        text = await resp.text()
        assert "(2 matching)" in text

    async def test_date_filter_without_tz_cookie_uses_utc(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild_xid, channel_xid, _ = self.seed_channel(factories)
        # No timezone_offset cookie -> dates interpreted as UTC. Asking for
        # 2024-02-01..2024-02-01 should match exactly the Feb 1 game.
        resp = await client.get(f"/g/{guild_xid}/c/{channel_xid}?from=2024-02-01&to=2024-02-01")
        assert resp.status == 200
        text = await resp.text()
        assert "(1 matching)" in text
        assert "SB#12" in text


@pytest.mark.asyncio
class TestWebRecordExport:
    async def test_user_export_success(
        self,
        client: ClientSession,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user-1")
        user2 = factories.user.create(xid=102, name="user-2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user1.xid)
        factories.play.create(game_id=game.id, user_xid=user2.xid)

        resp = await client.get(f"/u/{user1.xid}/export.csv")
        assert resp.status == 200
        assert resp.headers["Content-Type"].startswith("text/csv")
        assert "attachment" in resp.headers["Content-Disposition"]
        assert f"user-{user1.xid}" in resp.headers["Content-Disposition"]
        assert resp.headers.get("Content-Encoding") == "gzip"

        body = (await resp.read()).decode("utf-8")
        lines = body.strip().split("\r\n")
        assert lines[0] == "Game,Time,Guild,Channel,Format,Seats,Bracket,Locale,Link,Players"
        assert len(lines) == 2
        assert lines[1].startswith(f"{game.id},2020-01-01T00:00:00+00:00,guild,channel,Modern,2,")
        assert "user-1 (101)" in lines[1]
        assert "user-2 (102)" in lines[1]

    async def test_user_export_no_plays(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        user = factories.user.create(xid=101, name="user")

        resp = await client.get(f"/u/{user.xid}/export.csv")
        assert resp.status == 200
        body = (await resp.read()).decode("utf-8")
        assert body.strip() == "Game,Time,Guild,Channel,Format,Seats,Bracket,Locale,Link,Players"

    async def test_user_export_missing_user(
        self,
        client: ClientSession,
    ) -> None:
        resp = await client.get("/u/404/export.csv")
        assert resp.status == 404

    async def test_user_export_invalid_ids(self, client: ClientSession) -> None:
        resp = await client.get("/u/xyz/export.csv")
        assert resp.status == 404

    async def test_user_export_client_disconnect(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user.xid)

        # Simulate the client dropping the connection partway through the stream.
        monkeypatch.setattr(
            record.web.StreamResponse,
            "write",
            decoys.async_raising(ConnectionResetError("Cannot write to closing transport")),
        )

        with caplog.at_level("INFO"):
            resp = await client.get(f"/u/{user.xid}/export.csv")

        # The disconnect is swallowed: the request completes without a 500/traceback.
        assert resp.status == 200
        assert any("client disconnected" in r.message for r in caplog.records)

    async def test_user_export_client_disconnect_at_the_end(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user.xid)

        # Simulate the client dropping the connection as the export ends: the gzip stream is
        # finished, then sending its last bytes fails. Finishing it a second time would raise
        # `zlib.error: inconsistent stream state`, as it did in production.
        calls = 0

        async def drop_after_finishing(
            writer: http_writer.StreamWriter,
            chunk: bytes = b"",
        ) -> None:
            nonlocal calls
            calls += 1
            assert writer._compress is not None
            writer._compress.flush()
            raise ConnectionResetError("Cannot write to closing transport")

        monkeypatch.setattr(http_writer.StreamWriter, "write_eof", drop_after_finishing)

        resp = await client.get(f"/u/{user.xid}/export.csv")
        with pytest.raises(ClientPayloadError):
            await resp.read()  # the stream never ends

        # aiohttp treats the dropped connection as routine: no second finish, no traceback.
        assert calls == 1
        assert not any(r.name == "aiohttp.server" for r in caplog.records)

    async def test_user_export_client_disconnect_before_headers(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user.xid)

        # Simulate the client dropping the connection before the headers are sent.
        # Only the handler's own `prepare` call fails; aiohttp's follow-up call succeeds.
        original_prepare = record.web.StreamResponse.prepare
        calls = 0

        async def flaky_prepare(
            response: web.StreamResponse,
            request: web.BaseRequest,
        ) -> AbstractStreamWriter | None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ConnectionResetError("Cannot write to closing transport")
            return await original_prepare(response, request)

        monkeypatch.setattr(record.web.StreamResponse, "prepare", flaky_prepare)

        with caplog.at_level("INFO"):
            resp = await client.get(f"/u/{user.xid}/export.csv")

        # The disconnect is swallowed: the request completes without a 500/traceback.
        assert resp.status == 200
        assert any("client disconnected" in r.message for r in caplog.records)
        assert not any(r.name == "aiohttp.server" for r in caplog.records)

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @pytest.mark.parametrize("kind", ["user", "channel"])
    async def test_export_rejects_crawlers(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
        method: str,
        kind: str,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        # Crawlers are turned away before any records are read.
        refuse = decoys.async_raising(AssertionError("crawler export reached the database"))
        monkeypatch.setattr(record.services.plays, "stream_user_records", refuse)
        monkeypatch.setattr(record.services.plays, "stream_channel_records", refuse)
        path = (
            f"/u/{user.xid}/export.csv"
            if kind == "user"
            else f"/g/{guild.xid}/c/{channel.xid}/export.csv"
        )

        resp = await client.request(
            method,
            path,
            headers={"User-Agent": "Mozilla/5.0 (compatible; ShapBot/0.1.0)"},
        )

        assert resp.status == 403

    async def test_channel_export_success(
        self,
        client: ClientSession,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user-1")
        user2 = factories.user.create(xid=102, name="user-2")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user1.xid)
        factories.play.create(game_id=game.id, user_xid=user2.xid)

        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}/export.csv")
        assert resp.status == 200
        assert resp.headers["Content-Type"].startswith("text/csv")
        assert f"channel-{channel.xid}" in resp.headers["Content-Disposition"]
        assert resp.headers.get("Content-Encoding") == "gzip"

        body = (await resp.read()).decode("utf-8")
        lines = body.strip().split("\r\n")
        assert (
            lines[0] == "Game,Time,Guild,Channel,Format,Seats,Bracket,Locale,Link,User Name,User ID"
        )
        assert len(lines) == 3
        assert "user-1,101" in lines[1] or "user-1,101" in lines[2]
        assert "user-2,102" in lines[1] or "user-2,102" in lines[2]

    async def test_channel_export_no_plays(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}/export.csv")
        assert resp.status == 200
        body = (await resp.read()).decode("utf-8")
        assert body.strip() == (
            "Game,Time,Guild,Channel,Format,Seats,Bracket,Locale,Link,User Name,User ID"
        )

    async def test_channel_export_missing_guild(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        resp = await client.get(f"/g/404/c/{channel.xid}/export.csv")
        assert resp.status == 404

    async def test_channel_export_missing_channel(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        resp = await client.get(f"/g/{guild.xid}/c/404/export.csv")
        assert resp.status == 404

    async def test_channel_export_invalid_ids(self, client: ClientSession) -> None:
        resp = await client.get("/g/abc/c/xyz/export.csv")
        assert resp.status == 404

    async def test_user_export_hides_links_from_others(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        user = linked_game(factories, player_xid=42, show_links=False)
        rows = await export_rows(client, f"/u/{user}/export.csv")
        assert rows[1][LINK_COLUMN] == ""

    async def test_user_export_shows_links_to_the_player(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        # `owner_client` is logged in as xid 42, so this is the viewer's own export.
        user = linked_game(factories, player_xid=42, show_links=False)
        rows = await export_rows(owner_client, f"/u/{user}/export.csv")
        assert rows[1][LINK_COLUMN] == GAME_LINK

    async def test_channel_export_hides_links_from_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        linked_game(factories, player_xid=42, show_links=False)
        rows = await export_rows(client, "/g/201/c/301/export.csv")
        assert rows[1][LINK_COLUMN] == ""

    async def test_channel_export_hides_links_from_non_moderators(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        linked_game(factories, player_xid=7, show_links=False)
        rows = await export_rows(owner_client, "/g/201/c/301/export.csv")
        assert rows[1][LINK_COLUMN] == ""

    async def test_channel_export_shows_links_to_moderators(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        linked_game(factories, player_xid=7, show_links=False)
        rows = await export_rows(mod_client, "/g/201/c/301/export.csv")
        assert rows[1][LINK_COLUMN] == GAME_LINK

    async def test_channel_export_shows_public_links_to_anyone(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        linked_game(factories, player_xid=7, show_links=True)
        rows = await export_rows(client, "/g/201/c/301/export.csv")
        assert rows[1][LINK_COLUMN] == GAME_LINK

    async def test_exports_neutralize_spreadsheet_formulas(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        # The export query drops `:` and `@` from player names, so this formula avoids both.
        user = factories.user.create(xid=101, name='=HYPERLINK("evil.example","x")')
        guild = factories.guild.create(xid=201, name="+guild")
        channel = factories.channel.create(xid=301, name="@channel", guild=guild)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user.xid)

        channel_rows = await export_rows(client, f"/g/{guild.xid}/c/{channel.xid}/export.csv")
        user_rows = await export_rows(client, f"/u/{user.xid}/export.csv")

        # Game, Time, Guild, Channel, ..., User Name, User ID
        assert channel_rows[1][2:4] == ["'+guild", "'@channel"]
        assert channel_rows[1][9] == '\'=HYPERLINK("evil.example","x")'
        # The user export's Players cell starts with the first player's name.
        assert user_rows[1][2:4] == ["'+guild", "'@channel"]
        assert user_rows[1][9].startswith("'=HYPERLINK(")

    async def test_channel_export_other_guilds_channel(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        other_guild = factories.guild.create(xid=202, name="other")
        channel = factories.channel.create(xid=301, name="channel", guild=other_guild)
        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}/export.csv")
        assert resp.status == 404


def over_limit(calls: list[tuple[str | None, int]]) -> Callable[..., Awaitable[bool]]:
    """Stand in for `rate_limited`, recording each key and limit and always saying over."""

    async def check(request: web.Request, key: str | None = None, *, limit: int) -> bool:
        calls.append((key, limit))
        return True

    return check


def export_request(path: str, headers: dict[str, str]) -> web.Request:
    return make_mocked_request("GET", path, headers={"Host": "spellbot.test", **headers})


class TestCameFromOurSite:
    @pytest.mark.parametrize(
        ("headers", "expected"),
        [
            pytest.param({"Sec-Fetch-Site": "same-origin"}, True, id="our-link"),
            pytest.param({"Sec-Fetch-Site": "none"}, False, id="typed-or-bookmarked"),
            pytest.param({"Sec-Fetch-Site": "cross-site"}, False, id="another-site"),
            pytest.param(
                {"Sec-Fetch-Site": "none", "Referer": "https://spellbot.test/u/1"},
                False,
                id="fetch-site-beats-referer",
            ),
            pytest.param({"Referer": "https://spellbot.test/u/1?page=2"}, True, id="old-browser"),
            pytest.param({"Referer": "https://spellbot.test"}, False, id="bare-origin"),
            pytest.param({"Referer": "https://spellbot.test/u/2"}, False, id="another-page"),
            pytest.param({"Referer": "https://evil.test/u/1"}, False, id="another-host"),
            pytest.param({"Referer": "https://[bad"}, False, id="malformed"),
            pytest.param({}, False, id="neither"),
        ],
    )
    def test_headers(self, headers: dict[str, str], expected: bool) -> None:
        request = export_request("/u/1/export.csv?sort=id", headers)
        assert record.came_from_our_site(request) is expected


@pytest.mark.asyncio
class TestRecordLoadLimits:
    @pytest.mark.parametrize(
        ("path", "page"),
        [
            ("/u/101/export.csv", "/u/101"),
            ("/g/201/c/301/export.csv?dir=asc&sort=id", "/g/201/c/301?dir=asc&sort=id"),
        ],
    )
    async def test_exports_from_elsewhere_go_to_the_record_page(
        self,
        client: ClientSession,
        monkeypatch: pytest.MonkeyPatch,
        path: str,
        page: str,
    ) -> None:
        refuse = decoys.async_raising(AssertionError("export was fetched"))
        monkeypatch.setattr(record, "fetch_export", refuse)
        resp = await client.get(path, headers={"Sec-Fetch-Site": "none"}, allow_redirects=False)
        assert resp.status == 302
        assert resp.headers["Location"] == page

    @pytest.mark.parametrize("path", ["/u/101", "/g/201/c/301"])
    async def test_record_pages_are_rate_limited_per_ip(
        self,
        client: ClientSession,
        monkeypatch: pytest.MonkeyPatch,
        path: str,
    ) -> None:
        calls: list[tuple[str | None, int]] = []
        monkeypatch.setattr(record, "rate_limited", over_limit(calls))
        resp = await client.get(path)
        assert resp.status == 429
        assert resp.headers["Retry-After"] == "60"
        assert calls == [("records:127.0.0.1", record.RECORD_PAGE_RATE_LIMIT)]

    @pytest.mark.parametrize("path", ["/u/101/export.csv", "/g/201/c/301/export.csv"])
    async def test_exports_are_rate_limited_per_ip(
        self,
        client: ClientSession,
        monkeypatch: pytest.MonkeyPatch,
        path: str,
    ) -> None:
        calls: list[tuple[str | None, int]] = []
        monkeypatch.setattr(record, "rate_limited", over_limit(calls))
        resp = await client.get(path)
        assert resp.status == 429
        assert calls == [("export:127.0.0.1", record.EXPORT_RATE_LIMIT)]

    async def test_export_turned_away_when_all_slots_are_busy(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        monkeypatch.setattr(record, "export_slots", asyncio.Semaphore(0))
        resp = await client.get(f"/u/{user.xid}/export.csv")
        assert resp.status == 503
        assert resp.headers["Retry-After"] == str(record.EXPORT_BUSY_RETRY_AFTER_S)

    async def test_channel_export_turned_away_when_all_shared_slots_are_busy(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        player_xid = linked_game(factories, player_xid=101, show_links=True)
        busy = {f"slot:channel_export:{n}": "other" for n in range(record.CHANNEL_EXPORT_SLOTS)}
        serve_redis(monkeypatch, FakeRedis(data=busy))
        resp = await client.get("/g/201/c/301/export.csv")
        assert resp.status == 503
        assert resp.headers["Retry-After"] == str(record.EXPORT_BUSY_RETRY_AFTER_S)
        # User exports are small, so they don't need a shared slot.
        assert len(await export_rows(client, f"/u/{player_xid}/export.csv")) == 2

    async def test_export_is_sent_in_chunks(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            seats=3,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        for xid in (101, 102, 103):
            factories.user.create(xid=xid, name=f"player{xid}")
            factories.play.create(game_id=game.id, user_xid=xid)

        lines_sent: list[int] = []
        write = web.StreamResponse.write

        async def recording_write(self: web.StreamResponse, data: bytes) -> None:
            lines_sent.append(data.count(b"\n"))
            await write(self, data)

        monkeypatch.setattr(web.StreamResponse, "write", recording_write)
        monkeypatch.setattr(record, "EXPORT_CHUNK_LINES", 2)
        rows = await export_rows(client, "/g/201/c/301/export.csv")
        assert [row[-1] for row in rows[1:]] == ["101", "102", "103"]
        assert lines_sent == [1, 2, 1]  # the header, a full chunk, and the rest

    async def test_export_tells_the_page_when_it_starts(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        resp = await client.get(f"/u/{user.xid}/export.csv")
        cookie = resp.cookies[record.EXPORT_STARTED_COOKIE]
        assert cookie.value == "1"
        assert not cookie["httponly"]  # the page's script reads it
        page = await (await client.get(f"/u/{user.xid}")).text()
        assert f"exportStartedCookie = '{record.EXPORT_STARTED_COOKIE}'" in page

    async def test_export_frees_its_slot(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        user = factories.user.create(xid=101, name="user")
        await export_rows(client, f"/u/{user.xid}/export.csv")
        assert not record.export_slots.locked()

    async def test_export_releases_the_database_before_sending(
        self,
        client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        player_xid = linked_game(factories, player_xid=101, show_links=True)
        in_transaction: list[bool] = []
        write = web.StreamResponse.write

        async def recording_write(self: web.StreamResponse, data: bytes) -> None:
            in_transaction.append(DatabaseSession.in_transaction())
            await write(self, data)

        monkeypatch.setattr(web.StreamResponse, "write", recording_write)
        rows = await export_rows(client, f"/u/{player_xid}/export.csv")
        assert len(rows) == 2
        assert in_transaction == [False, False]


@pytest.mark.asyncio
class TestWebGameDetail:
    async def test_game_detail_started(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user1 = factories.user.create(xid=101, name="user-1")
        user2 = factories.user.create(xid=102, name="user-2")
        guild = factories.guild.create(xid=201, name="guild", show_links=True)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
            started_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        factories.play.create(game_id=game.id, user_xid=user1.xid, og_guild_xid=guild.xid)
        factories.play.create(game_id=game.id, user_xid=user2.xid, og_guild_xid=guild.xid)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_game_detail_shows_the_guild_war(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            guild=guild,
            channel=channel,
            war_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            war_title="Summer Clash",
        )

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "Guild War" in text
        assert "Summer Clash" in text
        # The id is shown too, so support can match a game to a war in Convoke.
        assert "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee" in text

    async def test_game_detail_shows_a_war_with_no_cached_title(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        # The title is only a cache of Convoke's; the row must still render without it.
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            guild=guild,
            channel=channel,
            war_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            war_title=None,
        )

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "Guild War" in text
        assert "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee" in text

    async def test_game_detail_omits_the_war_row_for_a_plain_game(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(id=1, guild=guild, channel=channel)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        assert "Guild War" not in await resp.text()

    async def test_game_detail_links_hidden_from_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        # show_links defaults to False, so an anonymous viewer must not see the link.
        guild = factories.guild.create(xid=201, name="guild", show_links=False)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
            voice_xid=401,
            voice_invite_link="https://discord.gg/invite",
        )
        factories.user.create(xid=101, name="user-1")
        factories.play.create(game_id=game.id, user_xid=101, og_guild_xid=guild.xid)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "https://example.com/play/abc" not in text
        assert "Game link" not in text
        assert "Voice channel" not in text
        assert "https://discord.com/channels/201/401" not in text
        assert "https://discord.gg/invite" not in text

    async def test_game_detail_links_shown_when_show_links_enabled(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild", show_links=True)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
        )

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "https://example.com/play/abc" in text

    async def test_game_detail_links_shown_to_player(
        self,
        client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild", show_links=False)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
        )
        factories.user.create(xid=101, name="user-1")
        factories.play.create(game_id=game.id, user_xid=101, og_guild_xid=guild.xid)
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (101, "player")
        )

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "https://example.com/play/abc" in text

    async def test_game_detail_links_hidden_from_non_player(
        self,
        client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild", show_links=False)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
        )
        factories.user.create(xid=101, name="user-1")
        factories.play.create(game_id=game.id, user_xid=101, og_guild_xid=guild.xid)
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (999, "stranger")
        )
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "https://example.com/play/abc" not in text

    async def test_game_detail_links_shown_to_moderator(
        self,
        client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild", show_links=False)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            status=GameStatus.STARTED.value,
            guild=guild,
            channel=channel,
            game_link="https://example.com/play/abc",
        )
        factories.user.create(xid=101, name="user-1")
        factories.play.create(game_id=game.id, user_xid=101, og_guild_xid=guild.xid)
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (999, "mod")
        )
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(True)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "https://example.com/play/abc" in text

    async def test_game_detail_pending(
        self,
        client: ClientSession,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        user = factories.user.create(xid=101, name="user-1")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=42,
            seats=4,
            status=GameStatus.PENDING.value,
            format=GameFormat.COMMANDER.value,
            guild=guild,
            channel=channel,
        )
        factories.queue.create(user_xid=user.xid, game_id=game.id, og_guild_xid=guild.xid)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "SB#42" in text
        assert "Queued" in text
        assert "user-1" in text

    async def test_game_detail_pending_blind_hides_queued_players(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        user = factories.user.create(xid=101, name="user-1")
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=42,
            seats=4,
            status=GameStatus.PENDING.value,
            guild=guild,
            channel=channel,
            blind=True,
        )
        factories.queue.create(user_xid=user.xid, game_id=game.id, og_guild_xid=guild.xid)

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "Queued (1)" in text
        assert "1 player name is hidden because this is a blind game." in text
        assert "user-1" not in text
        assert str(user.xid) not in text

    async def test_game_detail_with_cookies(
        self,
        client: ClientSession,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=7,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        resp = await client.get(
            f"/game/{game.id}",
            cookies={"timezone_offset": "480", "timezone_name": "America/Los_Angeles"},
        )
        assert resp.status == 200

    async def test_game_detail_nav_links(
        self,
        client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(id=5, guild=guild, channel=channel)
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)

        # Anonymous: the Active Queues link shows, the per-user link does not.
        resp = await client.get(f"/game/{game.id}")
        text = await resp.text()
        assert '<nav class="site-nav"' in text
        assert 'href="/queues"' in text
        assert "My Records" not in text

        # Logged in: the link to the viewer's own records page also shows. The
        # shared site header reads identity from the global nav context
        # (viewer_auth.get_viewer), the same session the handler sees in production.
        get_viewer_fake = stub(record, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (777, "Me")
        )
        get_viewer_fake = stub(viewer_auth, "get_viewer")
        decoy.when(await get_viewer_fake(request=ANY), ignore_extra_args=True).then_return(
            (777, "Me")
        )
        resp = await client.get(f"/game/{game.id}")
        text = await resp.text()
        assert 'href="/u/777"' in text
        assert ">My Records</a>" in text

    async def test_game_detail_missing(self, client: ClientSession) -> None:
        resp = await client.get("/game/99999")
        assert resp.status == 404

    async def test_game_detail_invalid_id(self, client: ClientSession) -> None:
        resp = await client.get("/game/abc")
        assert resp.status == 404

    async def test_game_detail_renders_post_game_report(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild", show_links=True)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel,
            game_metadata={
                "source": "convoke",
                "duration_minutes": 42,
                "winner": {"name": "user-1", "commander": "Atraxa"},
                "players": [
                    {"name": "user-1", "commander": "Atraxa", "turn_order": 1, "is_winner": True},
                    {"name": "user-2", "commander": "Kenrith", "turn_order": 2},
                ],
                "links": {"mythic_track": "https://mythictrack.com/g/abc"},
            },
        )

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "Post-Game Report" in text
        assert "Atraxa" in text
        assert "Kenrith" in text
        assert "https://mythictrack.com/g/abc" in text
        assert "Mythic Track" in text  # link key humanized

    async def test_game_detail_report_does_not_render_unsafe_link(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        """Defense-in-depth: the template must not render a non-http(s) link as an anchor."""
        guild = factories.guild.create(xid=201, name="guild", show_links=True)
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(
            id=1,
            seats=2,
            guild=guild,
            channel=channel,
            game_metadata={
                "source": "convoke",
                "links": {
                    "mythic_track": "https://mythictrack.com/g/abc",
                    "evil": "javascript:alert(document.cookie)",
                },
            },
        )

        resp = await client.get(f"/game/{game.id}")
        assert resp.status == 200
        text = await resp.text()
        assert "https://mythictrack.com/g/abc" in text
        assert "javascript:" not in text


@pytest.mark.asyncio
class TestWebGuildDetail:
    async def test_guild_detail(
        self,
        client: ClientSession,
        snapshot: SnapshotAssertion,
        factories: Factories,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        freezer.move_to(datetime(2020, 1, 1, tzinfo=UTC))
        guild = factories.guild.create(xid=201, name="guild")
        channel1 = factories.channel.create(xid=301, name="channel-one", guild=guild)
        channel2 = factories.channel.create(xid=302, name="channel-two", guild=guild)
        game1 = factories.game.create(
            id=1,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.MODERN.value,
            guild=guild,
            channel=channel1,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel1, game=game1, message_xid=901)
        game2 = factories.game.create(
            id=2,
            seats=2,
            status=GameStatus.STARTED.value,
            format=GameFormat.STANDARD.value,
            guild=guild,
            channel=channel2,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        factories.post.create(guild=guild, channel=channel2, game=game2, message_xid=902)

        resp = await client.get(f"/g/{guild.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert text == snapshot

    async def test_guild_detail_only_lists_channels_with_posts(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        posted = factories.channel.create(xid=301, name="posted", guild=guild)
        bare = factories.channel.create(xid=302, name="bare", guild=guild)
        game = factories.game.create(id=1, guild=guild, channel=posted)
        factories.post.create(guild=guild, channel=posted, game=game, message_xid=901)
        # A game without a post should not surface its channel.
        factories.game.create(id=2, guild=guild, channel=bare)

        resp = await client.get(f"/g/{guild.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert "posted" in text
        assert "bare" not in text
        assert f"/g/{guild.xid}/c/{posted.xid}" in text

    async def test_guild_detail_with_cookies(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        channel = factories.channel.create(xid=301, name="channel", guild=guild)
        game = factories.game.create(id=1, guild=guild, channel=channel)
        factories.post.create(guild=guild, channel=channel, game=game, message_xid=901)
        resp = await client.get(
            f"/g/{guild.xid}",
            cookies={"timezone_offset": "480", "timezone_name": "America/Los_Angeles"},
        )
        assert resp.status == 200

    async def test_guild_detail_no_channels(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        resp = await client.get(f"/g/{guild.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert "No channels with games yet." in text

    async def test_guild_detail_missing(self, client: ClientSession) -> None:
        resp = await client.get("/g/99999")
        assert resp.status == 404

    async def test_guild_detail_invalid_id(self, client: ClientSession) -> None:
        resp = await client.get("/g/abc")
        assert resp.status == 404

    async def test_guild_detail_hides_owner_controls_for_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild")
        resp = await client.get(f"/g/{guild.xid}")
        text = await resp.text()
        assert "Owner Controls" not in text


@pytest.mark.asyncio
class TestWebGuildPromote:
    async def test_owner_sees_controls_when_promote_enabled(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=201, name="guild", promote=True)
        resp = await owner_client.get(f"/g/{guild.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert "Owner Controls" in text
        assert "<strong>enabled</strong>" in text
        assert "Disable promotion" in text
        assert 'name="promote" value="false"' in text

    async def test_owner_sees_controls_when_promote_disabled(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=202, name="guild", promote=False)
        resp = await owner_client.get(f"/g/{guild.xid}")
        text = await resp.text()
        assert "Enable promotion" in text
        assert 'name="promote" value="true"' in text

    async def test_owner_can_disable_promotion(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=203, name="guild", promote=True)
        resp = await owner_client.post(
            f"/g/{guild.xid}/promote",
            data={"promote": "false"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}"
        # The change is persisted: re-rendering shows the disabled state.
        follow = await owner_client.get(f"/g/{guild.xid}")
        assert "<strong>disabled</strong>" in await follow.text()

    async def test_owner_can_enable_promotion(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=204, name="guild", promote=False)
        resp = await owner_client.post(
            f"/g/{guild.xid}/promote",
            data={"promote": "true"},
            allow_redirects=False,
        )
        assert resp.status == 302
        follow = await owner_client.get(f"/g/{guild.xid}")
        assert "<strong>enabled</strong>" in await follow.text()

    async def test_non_owner_cannot_post(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=205, name="guild", promote=True)
        resp = await client.post(
            f"/g/{guild.xid}/promote",
            data={"promote": "false"},
            allow_redirects=False,
        )
        assert resp.status == 403
        # The flag is untouched.
        follow = await client.get(f"/g/{guild.xid}")
        assert "Owner Controls" not in await follow.text()

    async def test_invalid_guild_id_is_404(
        self,
        owner_client: ClientSession,
    ) -> None:
        resp = await owner_client.post(
            "/g/abc/promote",
            data={"promote": "false"},
            allow_redirects=False,
        )
        assert resp.status == 404


@pytest.mark.asyncio
class TestWebGuildSettings:
    async def test_panel_hidden_for_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=701, name="guild")
        resp = await client.get(f"/g/{guild.xid}")
        text = await resp.text()
        assert "Server Settings" not in text
        # The analytics link is moderator-only and hidden from anonymous visitors.
        assert f"/g/{guild.xid}/analytics" not in text
        # Anonymous visitors are offered a login button that returns to this page.
        assert "Log in with Discord" in text
        assert f"/login?next=%2Fg%2F{guild.xid}" in text

    async def test_panel_hidden_for_non_moderator(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        guild = factories.guild.create(xid=702, name="guild")
        resp = await owner_client.get(f"/g/{guild.xid}")
        text = await resp.text()
        assert "Server Settings" not in text
        # Already-authenticated viewers are not shown the login prompt.
        assert "Log in with Discord" not in text

    async def test_panel_visible_for_moderator(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=703, name="guild", motd="hello world")
        resp = await mod_client.get(f"/g/{guild.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert "Server Settings" in text
        assert 'name="motd"' in text
        assert 'value="hello world"' in text
        # Moderators get a link to the analytics page in the subtitle.
        assert f"/g/{guild.xid}/analytics" in text
        assert "Log in with Discord" not in text
        # The column's doc (minus the marker) is shown as help text.
        assert "shown in all game posts on the server." in text
        assert "[web-editable]" not in text
        # Supported MOTD placeholders are documented next to the field.
        assert "Available placeholders" in text
        assert "${game_id}" in text
        assert "${player_name_1}" in text

    async def test_settings_update_persists(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(
            xid=704,
            name="guild",
            motd="old",
            show_links=False,
            voice_create=False,
        )
        resp = await mod_client.post(
            f"/g/{guild.xid}/settings",
            data={"motd": "new message", "show_links": "true"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}"
        updated = (
            await DatabaseSession.execute(select(Guild).where(Guild.xid == guild.xid))
        ).scalar_one()
        assert updated.motd == "new message"
        assert updated.show_links is True
        # Unchecked boolean fields are written as False.
        assert updated.voice_create is False

    async def test_settings_ignores_unlisted_fields(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=705, name="guild", banned=False, promote=True)
        resp = await mod_client.post(
            f"/g/{guild.xid}/settings",
            data={"motd": "x", "banned": "true", "promote": "false"},
            allow_redirects=False,
        )
        assert resp.status == 302
        updated = (
            await DatabaseSession.execute(select(Guild).where(Guild.xid == guild.xid))
        ).scalar_one()
        # Protected columns are not writable through the settings form.
        assert updated.banned is False
        assert updated.promote is True

    async def test_anonymous_cannot_post(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=706, name="guild", motd="keep")
        resp = await client.post(
            f"/g/{guild.xid}/settings",
            data={"motd": "hacked"},
            allow_redirects=False,
        )
        assert resp.status == 403
        updated = (
            await DatabaseSession.execute(select(Guild).where(Guild.xid == guild.xid))
        ).scalar_one()
        assert updated.motd == "keep"

    async def test_non_moderator_cannot_post(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        guild = factories.guild.create(xid=707, name="guild", motd="keep")
        resp = await owner_client.post(
            f"/g/{guild.xid}/settings",
            data={"motd": "hacked"},
            allow_redirects=False,
        )
        assert resp.status == 403

    async def test_invalid_guild_id_is_404(
        self,
        mod_client: ClientSession,
    ) -> None:
        resp = await mod_client.post(
            "/g/abc/settings",
            data={"motd": "x"},
            allow_redirects=False,
        )
        assert resp.status == 404


@pytest.mark.asyncio
class TestWebGuildAwards:
    async def test_panel_hidden_for_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=731, name="guild")
        factories.guild_award.create(guild=guild, count=5, role="Veteran", message="gg")
        resp = await client.get(f"/g/{guild.xid}")
        text = await resp.text()
        assert "Player Awards" not in text
        assert "Veteran" not in text

    async def test_panel_visible_for_moderator(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=732, name="guild")
        factories.guild_award.create(guild=guild, count=5, role="Veteran", message="gg")
        resp = await mod_client.get(f"/g/{guild.xid}")
        assert resp.status == 200
        text = await resp.text()
        # The guild page only summarizes awards and links out to the dedicated page;
        # the management forms now live on /g/{xid}/awards.
        assert "Player Awards" in text
        assert f"/g/{guild.xid}/awards" in text
        assert "Add an award" not in text
        # The summary lists each award's game count and role, but not its editor.
        assert "5 games" in text
        assert "@Veteran" in text

    async def test_awards_page_visible_for_moderator(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=750, name="guild")
        factories.guild_award.create(guild=guild, count=5, role="Veteran", message="gg")
        resp = await mod_client.get(f"/g/{guild.xid}/awards")
        assert resp.status == 200
        text = await resp.text()
        assert "Player Awards" in text
        assert "Add an award" in text
        assert "Veteran" in text
        assert f"/g/{guild.xid}/awards/add" in text

    async def test_awards_page_ordered_ascending_by_count(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=751, name="guild")
        factories.guild_award.create(guild=guild, count=50, role="Fifty", message="m")
        factories.guild_award.create(guild=guild, count=5, role="Five", message="m")
        factories.guild_award.create(guild=guild, count=20, role="Twenty", message="m")
        resp = await mod_client.get(f"/g/{guild.xid}/awards")
        assert resp.status == 200
        text = await resp.text()
        assert text.index("Five") < text.index("Twenty") < text.index("Fifty")

    async def test_awards_page_forbidden_for_non_moderator(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        guild = factories.guild.create(xid=752, name="guild")
        resp = await owner_client.get(f"/g/{guild.xid}/awards", allow_redirects=False)
        assert resp.status == 403

    async def test_awards_page_redirects_anonymous_to_login(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=753, name="guild")
        resp = await client.get(f"/g/{guild.xid}/awards", allow_redirects=False)
        assert resp.status == 302
        assert "/login" in resp.headers["Location"]

    async def test_awards_page_404_for_non_integer_guild(
        self,
        client: ClientSession,
    ) -> None:
        resp = await client.get("/g/not-a-number/awards", allow_redirects=False)
        assert resp.status == 404

    async def test_awards_page_404_for_unknown_guild(
        self,
        client: ClientSession,
    ) -> None:
        resp = await client.get("/g/999999/awards", allow_redirects=False)
        assert resp.status == 404

    async def test_add_award_persists(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=733, name="guild")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/add",
            data={
                "count": "10",
                "role": "@Veteran",
                "message": "Congrats!",
                "repeating": "true",
            },
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards"
        award = (
            await DatabaseSession.execute(
                select(GuildAward).where(GuildAward.guild_xid == guild.xid),
            )
        ).scalar_one()
        assert award.count == 10
        # A leading "@" on the role is stripped.
        assert award.role == "Veteran"
        assert award.message == "Congrats!"
        assert award.repeating is True

    async def test_slow_body_times_out_before_any_database_work(
        self,
        client: ClientSession,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        monkeypatch.setattr(tools, "REQUEST_BODY_TIMEOUT_S", 0.05)
        open_session = stub(tools, "db_session_manager")

        async def slow_body() -> AsyncGenerator[bytes]:
            yield b"count=1"
            await asyncio.Event().wait()  # the rest of the body never comes

        resp = await client.post(
            "/g/7903/awards/add",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=slow_body(),
            allow_redirects=False,
        )
        assert resp.status == 408
        decoy.verify(open_session(), times=0)

    async def test_add_award_rejects_a_moderator_role(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=7901, name="guild")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/add",
            data={"count": "1", "role": "Moderator (trial)", "message": "x"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards?award_error=privileged_role"
        awards = await DatabaseSession.execute(
            select(GuildAward).where(GuildAward.guild_xid == guild.xid),
        )
        assert awards.scalars().all() == []

    async def test_update_award_rejects_a_moderator_role(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=7902, name="guild")
        award = factories.guild_award.create(guild=guild, count=5, role="old", message="m")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/{award.id}/update",
            data={"count": "1", "role": "SpellBot Admin", "message": "m"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards?award_error=privileged_role"
        DatabaseSession.expire_all()
        unchanged = await DatabaseSession.get(GuildAward, award.id)
        assert unchanged is not None
        assert unchanged.role == "old"

    async def test_add_award_rejects_zero_count(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=734, name="guild")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/add",
            data={"count": "0", "role": "Veteran", "message": "x"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"].startswith(f"/g/{guild.xid}/awards?award_error=")
        count = (
            await DatabaseSession.execute(
                select(func.count())
                .select_from(GuildAward)
                .where(GuildAward.guild_xid == guild.xid),
            )
        ).scalar()
        assert (count or 0) == 0

    async def test_add_award_rejects_non_numeric_count(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=749, name="guild")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/add",
            data={"count": "not-a-number", "role": "Veteran", "message": "x"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards?award_error=bad_count"
        count = (
            await DatabaseSession.execute(select(func.count()).select_from(GuildAward))
        ).scalar()
        assert (count or 0) == 0

    async def test_add_award_requires_role(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=736, name="guild")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/add",
            data={"count": "5", "role": "  ", "message": "x"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert "award_error" in resp.headers["Location"]

    async def test_award_error_is_shown(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=737, name="guild")
        # A known code maps to a server-controlled message.
        resp = await mod_client.get(f"/g/{guild.xid}/awards?award_error=no_role")
        assert "An award needs a role to give or take." in await resp.text()
        # A crafted/unknown code is ignored — never reflected back into the page.
        resp = await mod_client.get(f"/g/{guild.xid}/awards?award_error=INJECTED_MARKER_XYZ")
        assert "INJECTED_MARKER_XYZ" not in await resp.text()

    async def test_update_award_persists(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=738, name="guild")
        award = factories.guild_award.create(
            guild=guild,
            count=5,
            role="old",
            message="old",
            repeating=False,
        )
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/{award.id}/update",
            data={"count": "15", "role": "new", "message": "new", "remove": "true"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards"
        DatabaseSession.expire_all()
        updated = (
            await DatabaseSession.execute(select(GuildAward).where(GuildAward.id == award.id))
        ).scalar_one()
        assert updated.count == 15
        assert updated.role == "new"
        assert updated.message == "new"
        assert updated.remove is True

    async def test_update_award_cross_guild_is_404(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=739, name="guild")
        other = factories.guild.create(xid=740, name="other")
        award = factories.guild_award.create(guild=other, count=5, role="r", message="m")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/{award.id}/update",
            data={"count": "1", "role": "x", "message": "y"},
            allow_redirects=False,
        )
        assert resp.status == 404

    async def test_delete_award(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=741, name="guild")
        award = factories.guild_award.create(guild=guild, count=5, role="r", message="m")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/{award.id}/delete",
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards"
        DatabaseSession.expire_all()
        assert await DatabaseSession.get(GuildAward, award.id) is None

    async def test_delete_award_cross_guild_is_404(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=742, name="guild")
        other = factories.guild.create(xid=743, name="other")
        award = factories.guild_award.create(guild=other, count=5, role="r", message="m")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/{award.id}/delete",
            allow_redirects=False,
        )
        assert resp.status == 404
        assert await DatabaseSession.get(GuildAward, award.id) is not None

    async def test_anonymous_cannot_add(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=744, name="guild")
        resp = await client.post(
            f"/g/{guild.xid}/awards/add",
            data={"count": "5", "role": "r", "message": "m"},
            allow_redirects=False,
        )
        assert resp.status == 403
        count = (
            await DatabaseSession.execute(select(func.count()).select_from(GuildAward))
        ).scalar()
        assert (count or 0) == 0

    async def test_non_moderator_cannot_delete(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        guild = factories.guild.create(xid=745, name="guild")
        award = factories.guild_award.create(guild=guild, count=5, role="r", message="m")
        resp = await owner_client.post(
            f"/g/{guild.xid}/awards/{award.id}/delete",
            allow_redirects=False,
        )
        assert resp.status == 403
        assert await DatabaseSession.get(GuildAward, award.id) is not None

    async def test_add_award_rejects_long_message(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=746, name="guild")
        long_message = "x" * (record.AWARD_MESSAGE_MAX + 1)
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/add",
            data={"count": "5", "role": "r", "message": long_message},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards?award_error=message_too_long"
        count = (
            await DatabaseSession.execute(select(func.count()).select_from(GuildAward))
        ).scalar()
        assert (count or 0) == 0

    async def test_non_moderator_cannot_update(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        guild = factories.guild.create(xid=747, name="guild")
        award = factories.guild_award.create(guild=guild, count=5, role="keep", message="m")
        resp = await owner_client.post(
            f"/g/{guild.xid}/awards/{award.id}/update",
            data={"count": "9", "role": "new", "message": "new"},
            allow_redirects=False,
        )
        assert resp.status == 403
        DatabaseSession.expire_all()
        unchanged = await DatabaseSession.get(GuildAward, award.id)
        assert unchanged is not None
        assert unchanged.role == "keep"

    async def test_update_award_rejects_invalid(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=748, name="guild")
        award = factories.guild_award.create(guild=guild, count=5, role="keep", message="keep")
        resp = await mod_client.post(
            f"/g/{guild.xid}/awards/{award.id}/update",
            data={"count": "5", "role": "  ", "message": "x"},  # blank role is invalid
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/awards?award_error=no_role"
        DatabaseSession.expire_all()
        unchanged = await DatabaseSession.get(GuildAward, award.id)
        assert unchanged is not None
        assert unchanged.role == "keep"

    async def test_invalid_ids_is_404(
        self,
        mod_client: ClientSession,
    ) -> None:
        resp = await mod_client.post(
            "/g/abc/awards/add",
            data={"count": "5", "role": "r", "message": "m"},
            allow_redirects=False,
        )
        assert resp.status == 404
        resp = await mod_client.post(
            "/g/abc/awards/1/update",
            data={"count": "5", "role": "r", "message": "m"},
            allow_redirects=False,
        )
        assert resp.status == 404
        resp = await mod_client.post(
            "/g/1/awards/xyz/delete",
            allow_redirects=False,
        )
        assert resp.status == 404


class TestAwardErrorRedirect:
    def test_known_code_is_passed_through(self) -> None:
        resp = record.award_error_redirect(123, "no_role")
        assert resp.headers["Location"] == "/g/123/awards?award_error=no_role"

    def test_unknown_code_is_dropped(self) -> None:
        # An unrecognized code must never be reflected into the redirect URL.
        resp = record.award_error_redirect(123, "totally-bogus")
        assert resp.headers["Location"] == "/g/123/awards"


@pytest.mark.asyncio
class TestWebChannelSettings:
    async def test_panel_hidden_for_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=711, name="guild")
        channel = factories.channel.create(xid=811, name="channel", guild=guild)
        resp = await client.get(f"/g/{guild.xid}/c/{channel.xid}")
        text = await resp.text()
        assert "Channel Settings" not in text
        # Anonymous visitors are offered a login button that returns to this page.
        assert "Log in with Discord" in text
        assert f"/login?next=%2Fg%2F{guild.xid}%2Fc%2F{channel.xid}" in text

    async def test_panel_visible_for_moderator(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=712, name="guild")
        channel = factories.channel.create(xid=812, name="channel", guild=guild)
        resp = await mod_client.get(f"/g/{guild.xid}/c/{channel.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert "Channel Settings" in text
        assert 'name="default_format"' in text
        assert 'name="default_seats"' in text
        assert "Log in with Discord" not in text
        # The column's doc (minus the marker) is shown as help text.
        assert "The default commander bracket for this channel" in text
        assert "[web-editable]" not in text
        # Supported MOTD placeholders are documented next to the field.
        assert "Available placeholders" in text
        assert "${game_id}" in text
        assert "${player_name_1}" in text

    async def test_settings_update_persists(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=713, name="guild")
        channel = factories.channel.create(
            xid=813,
            name="channel",
            guild=guild,
            default_seats=4,
            default_format=GameFormat.COMMANDER.value,
            blind_games=False,
        )
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={
                "default_seats": "2",
                "default_format": str(GameFormat.MODERN.value),
                "default_bracket": str(GameBracket.BRACKET_1.value),
                "motd": "channel motd",
                "blind_games": "true",
                # no longer a web-editable setting, so this is ignored
                "auto_verify": "true",
            },
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}/c/{channel.xid}"
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.default_seats == 2
        assert updated.default_format == GameFormat.MODERN.value
        assert updated.default_bracket == GameBracket.BRACKET_1.value
        assert updated.motd == "channel motd"
        assert updated.blind_games is True
        assert updated.auto_verify is False

    async def test_settings_update_to_mode(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=716, name="guild")
        channel = factories.channel.create(xid=816, name="channel", guild=guild, to_mode=False)

        # Enabling tournament organizer mode round-trips through the settings form.
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"to_mode": "true"},
            allow_redirects=False,
        )
        assert resp.status == 302
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.to_mode is True

        # Omitting the checkbox disables it again.
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"motd": "x"},
            allow_redirects=False,
        )
        assert resp.status == 302
        DatabaseSession.expire_all()
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.to_mode is False

    async def test_settings_update_competitive_mode(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=717, name="guild")
        channel = factories.channel.create(
            xid=817,
            name="channel",
            guild=guild,
            competitive_mode=False,
        )

        # Enabling competitive mode round-trips through the settings form.
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"competitive_mode": "true"},
            allow_redirects=False,
        )
        assert resp.status == 302
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.competitive_mode is True

        # Omitting the checkbox disables it again.
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"motd": "x"},
            allow_redirects=False,
        )
        assert resp.status == 302
        DatabaseSession.expire_all()
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.competitive_mode is False

    async def test_settings_rejects_invalid_enum(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=714, name="guild")
        channel = factories.channel.create(
            xid=814,
            name="channel",
            guild=guild,
            default_format=GameFormat.COMMANDER.value,
            default_seats=4,
        )
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"default_format": "99999", "default_seats": "100"},
            allow_redirects=False,
        )
        assert resp.status == 302
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        # Out-of-range values are ignored, leaving the originals intact.
        assert updated.default_format == GameFormat.COMMANDER.value
        assert updated.default_seats == 4

    async def test_anonymous_cannot_post(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=715, name="guild")
        channel = factories.channel.create(
            xid=815,
            name="channel",
            guild=guild,
            motd="keep",
        )
        resp = await client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"motd": "hacked"},
            allow_redirects=False,
        )
        assert resp.status == 403
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.motd == "keep"

    async def test_invalid_ids_is_404(
        self,
        mod_client: ClientSession,
    ) -> None:
        resp = await mod_client.post(
            "/g/abc/c/xyz/settings",
            data={"motd": "x"},
            allow_redirects=False,
        )
        assert resp.status == 404

    async def test_unknown_channel_is_404(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=718, name="guild")
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/404/settings",
            data={"motd": "x"},
            allow_redirects=False,
        )
        assert resp.status == 404

    async def test_other_guilds_channel_is_404(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        # The viewer moderates `guild`, which says nothing about a channel in `victim_guild`.
        guild = factories.guild.create(xid=719, name="guild")
        victim_guild = factories.guild.create(xid=720, name="victim")
        channel = factories.channel.create(
            xid=819,
            name="channel",
            guild=victim_guild,
            motd="keep",
            extra=None,
        )
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/settings",
            data={"motd": "hacked", "extra": "@everyone hacked"},
            allow_redirects=False,
        )
        assert resp.status == 404
        DatabaseSession.expire_all()
        updated = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one()
        assert updated.motd == "keep"
        assert updated.extra is None

    async def test_panel_hidden_for_other_guilds_channel(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=725, name="guild")
        victim_guild = factories.guild.create(xid=726, name="victim")
        channel = factories.channel.create(xid=825, name="channel", guild=victim_guild)
        resp = await mod_client.get(f"/g/{guild.xid}/c/{channel.xid}")
        assert resp.status == 404


@pytest.mark.asyncio
class TestWebChannelForget:
    async def test_forget_button_visible_for_moderator(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=721, name="guild")
        channel = factories.channel.create(xid=821, name="channel", guild=guild)
        resp = await mod_client.get(f"/g/{guild.xid}/c/{channel.xid}")
        assert resp.status == 200
        text = await resp.text()
        assert f"/g/{guild.xid}/c/{channel.xid}/forget" in text
        assert "Forget this channel" in text

    async def test_forget_deletes_channel(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=722, name="guild")
        channel = factories.channel.create(xid=822, name="channel", guild=guild)
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/forget",
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/g/{guild.xid}"
        DatabaseSession.expire_all()
        forgotten = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one_or_none()
        assert forgotten is None

    async def test_anonymous_cannot_forget(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=723, name="guild")
        channel = factories.channel.create(xid=823, name="channel", guild=guild)
        resp = await client.post(
            f"/g/{guild.xid}/c/{channel.xid}/forget",
            allow_redirects=False,
        )
        assert resp.status == 403
        still_there = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one_or_none()
        assert still_there is not None

    async def test_non_moderator_cannot_forget(
        self,
        owner_client: ClientSession,
        factories: Factories,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        viewer_is_moderator_fake = stub(record, "viewer_is_moderator")
        decoy.when(await viewer_is_moderator_fake(ANY, ANY)).then_return(False)
        guild = factories.guild.create(xid=724, name="guild")
        channel = factories.channel.create(xid=824, name="channel", guild=guild)
        resp = await owner_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/forget",
            allow_redirects=False,
        )
        assert resp.status == 403
        still_there = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one_or_none()
        assert still_there is not None

    async def test_invalid_ids_is_404(
        self,
        mod_client: ClientSession,
    ) -> None:
        resp = await mod_client.post(
            "/g/abc/c/xyz/forget",
            allow_redirects=False,
        )
        assert resp.status == 404

    async def test_other_guilds_channel_is_404(
        self,
        mod_client: ClientSession,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(xid=727, name="guild")
        victim_guild = factories.guild.create(xid=728, name="victim")
        channel = factories.channel.create(xid=827, name="channel", guild=victim_guild)
        resp = await mod_client.post(
            f"/g/{guild.xid}/c/{channel.xid}/forget",
            allow_redirects=False,
        )
        assert resp.status == 404
        DatabaseSession.expire_all()
        still_there = (
            await DatabaseSession.execute(select(Channel).where(Channel.xid == channel.xid))
        ).scalar_one_or_none()
        assert still_there is not None


@pytest.mark.asyncio
class TestWebUserBlocks:
    # `owner_client` is logged in as xid=42 (see web conftest), which `get_viewer`
    # surfaces as the viewer, so `/u/42` is that viewer's own profile.
    OWNER_XID = 42

    async def test_block_section_hidden_for_anonymous(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        resp = await client.get(f"/u/{self.OWNER_XID}")
        text = await resp.text()
        assert "Blocked Users" not in text
        # Anonymous visitors get a prompt to log in to manage their own list.
        assert "Log in with Discord" in text

    async def test_block_section_hidden_on_other_profile(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=999, name="someone-else")
        resp = await owner_client.get("/u/999")
        text = await resp.text()
        assert "Blocked Users" not in text
        # An authenticated viewer is not shown the login prompt.
        assert "Log in with Discord" not in text

    async def test_block_section_visible_on_own_profile(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        blocked = factories.user.create(xid=8100, name="blocked-player")
        factories.block.create(user_xid=self.OWNER_XID, blocked_user_xid=blocked.xid)
        resp = await owner_client.get(f"/u/{self.OWNER_XID}")
        assert resp.status == 200
        text = await resp.text()
        assert "Blocked Users" in text
        assert "Block a user" in text
        assert "blocked-player" in text
        assert f"/u/{self.OWNER_XID}/blocks/{blocked.xid}/remove" in text

    async def test_add_block_persists(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        target = factories.user.create(xid=8101, name="target")
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": str(target.xid)},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/u/{self.OWNER_XID}"
        block = (
            await DatabaseSession.execute(
                select(Block).where(
                    Block.user_xid == self.OWNER_XID,
                    Block.blocked_user_xid == target.xid,
                ),
            )
        ).scalar_one_or_none()
        assert block is not None

    @pytest.mark.parametrize(
        "target",
        [
            pytest.param("8102", id="unknown-id"),
            pytest.param("9" * 30, id="too-large"),
            pytest.param("²", id="non-ascii-digit"),
        ],
    )
    async def test_add_block_requires_an_existing_user(
        self,
        owner_client: ClientSession,
        factories: Factories,
        target: str,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": target},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/u/{self.OWNER_XID}?block_error=not_found"
        # No placeholder user is created for an id SpellBot has never seen.
        users = (await DatabaseSession.execute(select(func.count()).select_from(User))).scalar()
        assert users == 1
        count = (await DatabaseSession.execute(select(func.count()).select_from(Block))).scalar()
        assert (count or 0) == 0

    async def test_add_block_limit(
        self,
        owner_client: ClientSession,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(record.settings, "MAX_BLOCKED_USERS", 1)
        factories.user.create(xid=self.OWNER_XID, name="owner")
        factories.user.create(xid=8104, name="already-blocked")
        factories.block.create(user_xid=self.OWNER_XID, blocked_user_xid=8104)
        factories.user.create(xid=8105, name="one-too-many")

        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": "8105"},
            allow_redirects=False,
        )

        assert resp.status == 302
        assert resp.headers["Location"] == f"/u/{self.OWNER_XID}?block_error=limit"
        assert await DatabaseSession.get(Block, (self.OWNER_XID, 8105)) is None
        page = await owner_client.get(resp.headers["Location"])
        assert "Unblock someone to make room." in await page.text()

    async def test_add_block_by_name(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        target = factories.user.create(xid=8103, name="ByNamePlayer")
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": "bynameplayer"},  # case-insensitive name lookup
            allow_redirects=False,
        )
        assert resp.status == 302
        block = await DatabaseSession.get(Block, (self.OWNER_XID, target.xid))
        assert block is not None

    async def test_add_block_unknown_name_errors(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": "nobody-by-this-name"},
            allow_redirects=False,
        )
        assert resp.status == 302
        # The redirect carries only a fixed error code, never the user's typed input.
        assert resp.headers["Location"] == f"/u/{self.OWNER_XID}?block_error=not_found"
        assert "nobody-by-this-name" not in resp.headers["Location"]
        count = (await DatabaseSession.execute(select(func.count()).select_from(Block))).scalar()
        assert (count or 0) == 0

    async def test_block_error_ignores_unknown_codes(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        # A known code maps to a server-controlled message (apostrophe is HTML-escaped).
        resp = await owner_client.get(f"/u/{self.OWNER_XID}?block_error=self")
        assert "block yourself" in await resp.text()
        # A crafted/unknown code is ignored — never reflected back into the page.
        resp = await owner_client.get(f"/u/{self.OWNER_XID}?block_error=INJECTED_MARKER_XYZ")
        assert "INJECTED_MARKER_XYZ" not in await resp.text()

    async def test_add_block_self_rejected(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": str(self.OWNER_XID)},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert "block_error" in resp.headers["Location"]
        count = (await DatabaseSession.execute(select(func.count()).select_from(Block))).scalar()
        assert (count or 0) == 0

    async def test_add_block_empty_rejected(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": "   "},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert "block_error" in resp.headers["Location"]

    async def test_remove_block(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        target = factories.user.create(xid=8104, name="target")
        factories.block.create(user_xid=self.OWNER_XID, blocked_user_xid=target.xid)
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/{target.xid}/remove",
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == f"/u/{self.OWNER_XID}"
        block = await DatabaseSession.get(Block, (self.OWNER_XID, target.xid))
        assert block is None

    async def test_anonymous_cannot_add(
        self,
        client: ClientSession,
        factories: Factories,
    ) -> None:
        factories.user.create(xid=self.OWNER_XID, name="owner")
        target = factories.user.create(xid=8105, name="target")
        resp = await client.post(
            f"/u/{self.OWNER_XID}/blocks/add",
            data={"target": str(target.xid)},
            allow_redirects=False,
        )
        assert resp.status == 403
        count = (await DatabaseSession.execute(select(func.count()).select_from(Block))).scalar()
        assert (count or 0) == 0

    async def test_cannot_add_to_other_profile(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        # The viewer (42) cannot modify another user's (999) block list.
        factories.user.create(xid=999, name="someone-else")
        target = factories.user.create(xid=8106, name="target")
        resp = await owner_client.post(
            "/u/999/blocks/add",
            data={"target": str(target.xid)},
            allow_redirects=False,
        )
        assert resp.status == 403

    async def test_cannot_remove_from_other_profile(
        self,
        owner_client: ClientSession,
        factories: Factories,
    ) -> None:
        other = factories.user.create(xid=999, name="someone-else")
        target = factories.user.create(xid=8107, name="target")
        factories.block.create(user_xid=other.xid, blocked_user_xid=target.xid)
        resp = await owner_client.post(
            f"/u/999/blocks/{target.xid}/remove",
            allow_redirects=False,
        )
        assert resp.status == 403
        assert await DatabaseSession.get(Block, (other.xid, target.xid)) is not None

    async def test_invalid_ids_is_404(
        self,
        owner_client: ClientSession,
    ) -> None:
        resp = await owner_client.post(
            "/u/abc/blocks/add",
            data={"target": "1"},
            allow_redirects=False,
        )
        assert resp.status == 404
        resp = await owner_client.post(
            f"/u/{self.OWNER_XID}/blocks/xyz/remove",
            allow_redirects=False,
        )
        assert resp.status == 404


class TestCsvCell:
    @pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
    def test_formula_prefixes_are_quoted(self, prefix: str) -> None:
        assert record.csv_cell(f"{prefix}SUM(A1)") == f"'{prefix}SUM(A1)"

    @pytest.mark.parametrize("value", ["guild", "", 42, None, "a=b"])
    def test_other_values_are_unchanged(self, value: str | int | None) -> None:
        assert record.csv_cell(value) == value


class TestFormChoice:
    def test_missing_returns_none(self) -> None:
        assert record.form_choice({}, "default_seats", record.VALID_SEATS) is None

    def test_non_numeric_returns_none(self) -> None:
        # A value that cannot be coerced to int must be treated as absent, not raise.
        form = {"default_seats": "lots"}
        assert record.form_choice(form, "default_seats", record.VALID_SEATS) is None

    def test_out_of_range_returns_none(self) -> None:
        form = {"default_seats": "99"}
        assert record.form_choice(form, "default_seats", record.VALID_SEATS) is None

    def test_valid_value_is_returned(self) -> None:
        form = {"default_seats": "4"}
        assert record.form_choice(form, "default_seats", record.VALID_SEATS) == 4


class TestParseChannelSettings:
    def test_valid_default_service_is_included(self) -> None:
        service = next(iter(record.VALID_SERVICES))
        values = record.parse_channel_settings({"default_service": str(service)})
        assert values["default_service"] == service

    def test_invalid_default_service_is_omitted(self) -> None:
        values = record.parse_channel_settings({"default_service": "99999"})
        assert "default_service" not in values


class TestLoginUrl:
    def test_returns_to_safe_relative_path(self, decoy: Decoy) -> None:
        request = decoy.mock(cls=web.Request)
        decoy.when(request.path).then_return("/g/1/audit")
        assert record.login_url(request) == "/login?next=%2Fg%2F1%2Faudit"

    def test_hostile_path_falls_back_to_root(self, decoy: Decoy) -> None:
        # A protocol-relative request target must not be reflected into `next`.
        request = decoy.mock(cls=web.Request)
        decoy.when(request.path).then_return("//evil.example/x")
        assert record.login_url(request) == "/login?next=%2F"


class TestLocalDayToUtc:
    def test_shifts_by_the_viewers_offset(self) -> None:
        day = date(2020, 1, 1)
        start = record.local_day_to_utc(day, 480, end_of_day=False)
        assert start == datetime(2020, 1, 1, 8, tzinfo=UTC)
        end = record.local_day_to_utc(day, None, end_of_day=True)
        assert end == datetime(2020, 1, 2, tzinfo=UTC)

    @pytest.mark.parametrize(
        ("day", "offset", "end_of_day"),
        [
            pytest.param(date.max, None, True, id="after-the-last-day"),
            pytest.param(date.max, 24 * 60, False, id="a-day-west-of-the-last-day"),
            pytest.param(date.min, -60, False, id="east-of-the-first-day"),
        ],
    )
    def test_no_boundary_past_the_representable_dates(
        self,
        day: date,
        offset: int | None,
        end_of_day: bool,
    ) -> None:
        assert record.local_day_to_utc(day, offset, end_of_day=end_of_day) is None


class TestViewerTimezone:
    @staticmethod
    def timezone_of(cookies: dict[str, str]) -> tuple[int | None, str | None]:
        header = "; ".join(f"{name}={value}" for name, value in cookies.items())
        return record.viewer_timezone(make_mocked_request("GET", "/", headers={"Cookie": header}))

    def test_real_values_pass_through(self) -> None:
        cookies = {"timezone_offset": "-840", "timezone_name": "Pacific/Kiritimati"}
        assert self.timezone_of(cookies) == (-840, "Pacific/Kiritimati")

    def test_missing_cookies(self) -> None:
        assert self.timezone_of({}) == (None, None)

    @pytest.mark.parametrize("offset", ["1441", "-1441", "9" * 30, "9" * 5000, "abc"])
    def test_rejects_impossible_offsets(self, offset: str) -> None:
        assert self.timezone_of({"timezone_offset": offset}) == (None, None)

    @pytest.mark.parametrize("name", ["Not/AZone", "../../etc/passwd", "/abs", "America/"])
    def test_rejects_unknown_zones(self, name: str) -> None:
        assert self.timezone_of({"timezone_offset": "60", "timezone_name": name}) == (60, None)
