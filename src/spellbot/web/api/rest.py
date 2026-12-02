# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import json
import logging
import re
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC
from typing import TYPE_CHECKING, Any

import aiohttp
import tenacity
from aiohttp import web
from ddtrace.trace import tracer

from spellbot import services
from spellbot.database import db_session_manager
from spellbot.integrations import castlog
from spellbot.metrics import add_span_error
from spellbot.models import PIN_LENGTH, Guild, User
from spellbot.services.games import MetadataWrite
from spellbot.settings import settings
from spellbot.web.tools import (
    already_rate_limited,
    parse_id,
    rate_limited,
    read_body,
    route_id,
    tag_web_request,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import QueryableAttribute

    from spellbot.data import GameData, UserData

logger = logging.getLogger(__name__)

routes = web.RouteTableDef()

UNRECOVERABLE = {400, 401, 403, 404}


# Process-wide aiohttp client session, lazily created on first use and reused
# for the lifetime of the process. aiohttp recommends a single long-lived
# session per application rather than creating a new one per request.
@dataclass
class HttpSessionHolder:
    session: aiohttp.ClientSession | None = None


shared = HttpSessionHolder()


def get_http_session() -> aiohttp.ClientSession:
    if shared.session is None or shared.session.closed:
        shared.session = aiohttp.ClientSession()
    return shared.session


async def close_http_session() -> None:
    if shared.session is not None and not shared.session.closed:
        await shared.session.close()
    shared.session = None


def reply(
    data: dict[str, Any] | None = None,
    *,
    status: int | None = None,
    error: str | None = None,
) -> web.Response:
    data = data or {}
    status = status or (200 if error is None else 500)
    if error is None:
        return web.json_response({"result": data}, status=status)
    return web.json_response({"error": error}, status=status)


# A play's PIN, as `generate_pin` makes them: exactly `PIN_LENGTH` ASCII digits.
PIN_PATTERN = re.compile(rf"[0-9]{{{PIN_LENGTH}}}")


async def parse_verify_request(request: web.Request) -> tuple[int, int, int, str]:
    """Read a verify request's game, user, guild, and PIN, or raise `ValueError` saying why not."""
    game_id = route_id(request, "game")
    payload = await request.json()
    try:
        user_xid = payload_id(payload["user_xid"], User.xid)
        guild_xid = payload_id(payload["guild_xid"], Guild.xid)
        pin = payload["pin"]
    except KeyError as e:
        msg = f"missing key: {e}"
        raise ValueError(msg) from e
    except TypeError as e:
        msg = "Verify request must be a JSON object"
        raise ValueError(msg) from e
    if not isinstance(pin, str) or not PIN_PATTERN.fullmatch(pin):
        msg = f"pin must be a string of {PIN_LENGTH} digits"
        raise ValueError(msg)
    return game_id, user_xid, guild_xid, pin


@routes.post(r"/api/game/{game}/verify")
@tracer.wrap(name="rest", resource="game_verify_endpoint")
async def game_verify_endpoint(request: web.Request) -> web.Response:
    tag_web_request(request)
    try:
        game_id, user_xid, guild_xid, pin = await parse_verify_request(request)
    except ValueError as e:
        if await rate_limited(request):
            return reply({}, error="Rate limited", status=429)
        return reply(error=str(e), status=400)

    # Wrong PINs count against the game, and once it has had too many, no PIN for it is
    # checked, right or wrong, until the window passes. Checking before verifying is what
    # stops a brute force; otherwise the right guess would still get through. Right PINs
    # don't count, so verifying a game's real players never runs into the limit.
    attempts_key = f"game_verify:{game_id}"
    if await already_rate_limited(request, attempts_key):
        return reply({}, error="Rate limited", status=429)
    try:
        async with db_session_manager():
            verified = await services.plays.verify_game_pin(
                game_id=game_id,
                user_xid=user_xid,
                guild_xid=guild_xid,
                pin=pin,
            )
    except Exception as ex:
        # The exception's text can include SQL, so it's logged but not sent back.
        add_span_error(ex)
        logger.exception("failed to verify a game PIN")
        return reply(error="Internal error")
    if not verified:
        await rate_limited(request, attempts_key)
    return reply({"verified": verified})


@tracer.wrap(name="rest", resource="game_record_embed")
def game_record_embed(
    *,
    game_data: GameData,
    players: list[UserData],
    commanders: dict[int | None, str],
    winner_xid: int | None,
    tracker_xid: int,
    tracker_name: str | None,
) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    winner_name = next((p.name for p in players if p.xid == winner_xid), None)
    winner_commander = commanders.get(winner_xid)
    has_winner = winner_xid and winner_name and winner_commander
    if has_winner:
        value = f"<@{winner_xid}> ({winner_name}) - {winner_commander}"
        fields = [{"name": "🎉 Winner 🎉", "value": value}]
    else:
        fields = [{"name": "No Winner", "value": "Draw game"}]
    fields.append(
        {
            "name": "Players",
            "value": "\n".join(f"• <@{p.xid}> ({p.name}) - {commanders[p.xid]}" for p in players),
        },
    )
    tracker = f"<@{tracker_xid}> ({tracker_name})" if tracker_name else f"<@{tracker_xid}>"
    description = f"A game you played was tracked by {tracker}."
    if has_winner:
        description += f" The winner was marked as <@{winner_xid}> ({winner_name})."
    else:
        description += " No winner was marked, the game ended in a draw."
    jump_link = game_data.jump_links.get(game_data.guild_xid)
    channel_xid = game_data.channel_xid
    started_at = game_data.started_at
    assert started_at is not None
    started_at_ts = int(started_at.replace(tzinfo=UTC).timestamp())
    game_start = f"<t:{started_at_ts}>"
    description += (
        f"\n\nThe game was played in <#{channel_xid}> on {game_start}. "
        f"[Jump to the original game post]({jump_link}) to see more details."
        f"\n\n_If the winner is incorrect, please contact the server mods for help._"
    )
    return {
        "content": "",
        "embeds": [
            {
                "author": {
                    "name": "Your game was tracked on Mythic Track!",
                    "icon_url": settings.ICO_URL,
                },
                "description": description,
                "fields": fields,
                "color": settings.INFO_EMBED_COLOR,
                "footer": {"text": f"SpellBot Game ID: #SB{game_data.id}"},
            },
        ],
    }


def retry_if_not_unrecoverable(exc: BaseException) -> bool:
    return not isinstance(exc, aiohttp.ClientResponseError) or exc.status not in UNRECOVERABLE


@tenacity.retry(
    stop=tenacity.stop_after_attempt(5),
    before_sleep=tenacity.before_sleep_log(logger, logging.WARNING),
    after=tenacity.after_log(logger, logging.INFO),
    wait=tenacity.wait_exponential(multiplier=1, min=4, max=10),
    retry=tenacity.retry_if_exception(retry_if_not_unrecoverable),
)
async def post_with_retry(
    session: aiohttp.ClientSession,
    path: str,
    payload: dict[str, Any] | None = None,
    method: str = "post",
) -> dict[str, Any]:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bot {settings.BOT_TOKEN}",
    }
    op = getattr(session, method)
    async with op(
        f"https://discord.com/api{path}",
        headers=headers,
        json=payload,
    ) as response:
        response.raise_for_status()
        return await response.json()


@tracer.wrap(name="rest", resource="send_message")
async def send_message(channel_xid: int, message: dict[str, Any]) -> dict[str, Any] | None:
    logger.info("Sending message to channel %s...", channel_xid)
    try:
        return await post_with_retry(
            get_http_session(),
            f"/channels/{channel_xid}/messages",
            message,
        )
    except Exception as ex:
        logger.warning("Send message failure: %s", ex, exc_info=True)
    return None


@tracer.wrap(name="rest", resource="send_dm")
async def send_dm(user_xid: int, message: dict[str, Any]) -> None:
    logger.info("Beginning DM send to user %s...", user_xid)
    try:
        session = get_http_session()
        # create dm channel
        dm_channel = await post_with_retry(
            session,
            "/users/@me/channels",
            {"recipient_id": user_xid},
        )
        logger.info("DM channel to user %s created", user_xid)

        # then send message to dm channel
        channel_xid = dm_channel["id"]
        logger.info("Sending DM to user %s...", user_xid)
        dm_message = await post_with_retry(
            session,
            f"/channels/{channel_xid}/messages",
            message,
        )
        logger.info("Sent DM to user %s with response: %s", user_xid, json.dumps(dm_message))

    except aiohttp.ClientResponseError as ex:
        if ex.status in UNRECOVERABLE:
            logger.info("Not allowed to DM this user: %s", user_xid)
    except Exception as ex:
        logger.warning("Discord API failure: %s", ex, exc_info=True)


def payload_id(value: object, column: QueryableAttribute[int]) -> int:
    """
    Parse an id from a JSON body, sent as a number or a string of digits (see `parse_id`).

    Raises `ValueError` for anything else, including ids too big for `column`. No other JSON
    value (a float, bool, null, list, or object) reads as plain digits.
    """
    return parse_id(str(value), column)


async def resolve_user_xid(value: Any) -> int | None:
    """Resolve a user xid from a number, a string of digits, or a username."""
    with suppress(ValueError):
        return payload_id(value, User.xid)
    if isinstance(value, str):
        return await services.users.get_xid_by_name(value)
    return None


# Longest commander text a record may carry. Real names, partner pairs included, are far
# shorter. The cap stops a token from filling the players' DMs with arbitrary text.
MAX_COMMANDER_LENGTH = 100

# Characters Discord reads as inline markdown (links, emphasis, code, spoilers) or as the start
# of `<@id>`-style syntax. A backslash in front of each makes it literal.
INLINE_MARKDOWN = re.compile(r"([\\*_~|`\[\]()<])")


def commander_text(raw: str) -> str:
    """
    Make a reported commander safe to show in a DM: one bounded line of plain text.

    Collapsing whitespace onto one line means nothing can start a heading, quote or list,
    escaping inline markdown stops masked links, and a zero-width space after `@` stops
    `@everyone`-style mentions.
    """
    text = " ".join(raw.split())[:MAX_COMMANDER_LENGTH]
    return INLINE_MARKDOWN.sub(r"\\\1", text).replace("@", "@\u200b")


async def resolve_record_players(
    players_data: Any,
) -> tuple[list[int], dict[int | None, str]] | str:
    """Resolve a record request's players into their xids and commanders, or an error message."""
    if not players_data:
        return "No players provided"
    if not isinstance(players_data, list):
        return "Invalid player data"
    commanders: dict[int | None, str] = {}
    player_xids: list[int] = []
    for p in players_data:
        if not isinstance(p, dict) or "xid" not in p or not isinstance(p.get("commander"), str):
            return "Invalid player data"
        xid = await resolve_user_xid(p["xid"])
        if xid is None:
            return f"Player not found: {p['xid']}"
        player_xids.append(xid)
        commanders[xid] = commander_text(p["commander"])
    return player_xids, commanders


@routes.post(r"/api/game/{game}/record")
@tracer.wrap(name="rest", resource="game_record_endpoint")
async def game_record_endpoint(request: web.Request) -> web.Response:
    tag_web_request(request)
    if (too_slow := await read_body(request)) is not None:
        return too_slow
    async with db_session_manager():
        try:
            game_id = route_id(request, "game")
        except ValueError:
            return reply(error="Invalid game ID", status=400)
        if not (game_data := await services.games.get(game_id)):
            return reply(error="Game not found", status=404)
        try:
            payload = await request.json()
        except ValueError:
            return reply(error="Invalid JSON body", status=400)
        if not isinstance(payload, dict):
            return reply(error="Record must be a JSON object", status=400)

        # Resolve tracker (required)
        if not payload.get("tracker"):
            return reply(error="Tracker ID is required", status=400)
        tracker_xid = await resolve_user_xid(payload.get("tracker"))
        if tracker_xid is None:
            return reply(error="Tracker not found", status=400)

        # Resolve winner (optional)
        winner_xid = await resolve_user_xid(payload.get("winner"))

        players_data = payload.get("players")
        resolved = await resolve_record_players(players_data)
        if isinstance(resolved, str):
            return reply(error=resolved, status=400)
        player_xids, commanders = resolved

        # Everyone listed gets a DM, so the list must be exactly the game's players, each once.
        # Otherwise a token could have the bot DM anyone it likes.
        plays = await services.plays.get_plays_by_game_id(game_id)
        if sorted(player_xids) != sorted(play.user_xid for play in plays):
            return reply(error="Players don't match the game's players", status=400)
        players = await services.users.get_players_by_xid(player_xids)
        # The tracker doesn't have to be one of the players in the game.
        tracker = await services.users.get(tracker_xid)
        embed = game_record_embed(
            game_data=game_data,
            players=players,
            commanders=commanders,
            winner_xid=winner_xid,
            tracker_xid=tracker_xid,
            tracker_name=tracker.name if tracker else None,
        )
        logger.info("Sending DMs to players %s...", ", ".join(str(x) for x in player_xids))
        notify_player_tasks = [send_dm(player_xid, embed) for player_xid in player_xids]
        await asyncio.gather(*notify_player_tasks)
        return reply({"success": True})


MAX_METADATA_PLAYERS = 64
MAX_METADATA_LINKS = 32


def is_http_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def sanitize_metadata(payload: dict[str, Any]) -> str | None:
    """
    Validate and normalize a post-game report in place.

    Returns an error message when the payload is malformed, or `None` on success.
    Bounds the `players` and `links` collections so a token cannot store an
    unbounded blob, and drops any link value that is not an http(s) URL — this
    prevents `javascript:`/`data:` URIs from becoming stored XSS on the public
    game detail page, which renders each link as an `<a href>`.
    """
    # A time that is present but unparseable or in the future is rejected, so a stored one is
    # always valid. `set_metadata` casts `reported_at` in SQL for its stale-write guard, and
    # `start_from_report` stores `started_at` as the game's start.
    for key in ("reported_at", "started_at", "ended_at"):
        if payload.get(key) is not None and services.games.report_timestamp(payload, key) is None:
            return f"invalid {key}"
    players = payload.get("players")
    if players is not None:
        if not isinstance(players, list):
            return "players must be a list"
        if len(players) > MAX_METADATA_PLAYERS:
            return "too many players"
    links = payload.get("links")
    if links is not None:
        if not isinstance(links, dict):
            return "links must be an object"
        if len(links) > MAX_METADATA_LINKS:
            return "too many links"
        payload["links"] = {key: value for key, value in links.items() if is_http_url(value)}
    return None


@routes.post(r"/api/game/{game}/metadata")
@tracer.wrap(name="rest", resource="game_metadata_endpoint")
async def game_metadata_endpoint(request: web.Request) -> web.Response:
    """Store a post-game report for a game (match time, winner, commanders, links, etc.)."""
    tag_web_request(request)
    if (too_slow := await read_body(request)) is not None:
        return too_slow
    async with db_session_manager():
        try:
            game_id = route_id(request, "game")
        except ValueError:
            return reply(error="Invalid game ID", status=400)
        try:
            payload = await request.json()
        except ValueError:
            return reply(error="Invalid JSON body", status=400)
        if not isinstance(payload, dict):
            return reply(error="Metadata must be a JSON object", status=400)
        if (error := sanitize_metadata(payload)) is not None:
            return reply(error=error, status=400)
        write = await services.games.set_metadata(game_id, payload)
        if write is MetadataWrite.MISSING:
            return reply(error="Game not found", status=404)
        if write is MetadataWrite.STALE:
            # A newer report already won locally, so forwarding this one would only make
            # Castlog regress to data we have ourselves rejected.
            return reply({"success": True})
        await services.games.start_from_report(game_id, payload)
        # Castlog needs a stable key to tell a re-report of a match it already has from a
        # brand new match. The game id only ever arrives in the URL, so add it here rather
        # than trusting the reporter to include it in the body.
        castlog_data = await castlog.report_match(payload | {"spellbot_game_id": game_id})
        castlog_url = castlog_data.get("castlog_url") if castlog_data else None
        if is_http_url(castlog_url):
            payload.setdefault("links", {})
            payload["links"]["castlog"] = castlog_url
            await services.games.set_metadata(game_id, payload)
        return reply({"success": True})
