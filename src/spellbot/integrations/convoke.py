# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum
from time import monotonic
from typing import TYPE_CHECKING, Any, TypedDict

import httpx

from spellbot import services
from spellbot.data import GameLinkDetails
from spellbot.enums import COMMANDER_FORMATS, GameBracket, GameFormat
from spellbot.integrations.http_errors import USER_AGENT, Integration, request_with_retries
from spellbot.metrics import add_span_error
from spellbot.models import Game, column_length
from spellbot.settings import settings

if TYPE_CHECKING:
    from spellbot.data import GameData, PlayerDataDict

logger = logging.getLogger(__name__)

SUPPORTED_LOCALES = ["de", "en", "es", "fr", "it", "ja", "pt"]
RETRY_ATTEMPTS = 3
TIMEOUT_S = 3
MAX_GUILD_NAME_LEN = column_length(Game.convoke_guild_name)
MAX_GUILD_URL_LEN = column_length(Game.convoke_guild_url)
# How long the live Guild Wars list is reused, and how long a failed fetch is.
LIVE_GUILD_WARS_TTL_S = 60.0
LIVE_GUILD_WARS_RETRY_S = 10.0


class ConvokeGameTypes(Enum):
    Commander = "commander"
    Standard = "standard"
    Modern = "modern"
    Planechase = "planechase-commander"
    Horde = "horde-commander"
    Other = "other"


class LiveGuildWar(TypedDict):
    id: str
    title: str
    slug: str
    status: str


# Seat bounds Convoke enforces on Guild War matches. These are the single source of
# truth for the `/war` seat choices, the validation in `LookingForGameAction`, and the
# error message shown when a channel's default seat count falls outside them.
MIN_WAR_SEATS = 2
MAX_WAR_SEATS = 8
DEFAULT_WAR_SEATS = 4


# Convoke also seats Pauper EDH as a Commander game.
CONVOKE_COMMANDER_FORMATS = COMMANDER_FORMATS | {GameFormat.PAUPER_EDH}


def convoke_game_format(format: GameFormat) -> ConvokeGameTypes:
    match format:
        case _ if format in CONVOKE_COMMANDER_FORMATS:
            return ConvokeGameTypes.Commander
        case GameFormat.MODERN:
            return ConvokeGameTypes.Modern
        case GameFormat.STANDARD:
            return ConvokeGameTypes.Standard
        case GameFormat.HORDE_MAGIC:
            return ConvokeGameTypes.Horde
        case GameFormat.PLANECHASE:
            return ConvokeGameTypes.Planechase
        case _:
            return ConvokeGameTypes.Other


async def fetch_live_guild_wars(client: httpx.AsyncClient) -> list[LiveGuildWar]:
    """Return Guild Wars currently open for matchmaking on Convoke."""
    endpoint = f"{settings.CONVOKE_ROOT}/guild-wars/live"
    headers = {"user-agent": USER_AGENT}
    resp = await client.get(endpoint, headers=headers)
    resp.raise_for_status()
    data = resp.json()
    wars_raw = data.get("wars") if isinstance(data, dict) else None
    if not isinstance(wars_raw, list):
        return []

    wars: list[LiveGuildWar] = []
    for row in wars_raw:
        if not isinstance(row, dict):
            continue
        war_id = row.get("id")
        title = row.get("title")
        slug = row.get("slug")
        status = row.get("status")
        if not isinstance(war_id, str) or not isinstance(title, str):
            continue
        wars.append(
            {
                "id": war_id,
                "title": title,
                "slug": slug if isinstance(slug, str) else war_id,
                "status": status if isinstance(status, str) else "active",
            },
        )
    return wars


@dataclass
class LiveGuildWarsCache:
    wars: list[LiveGuildWar] = field(default_factory=list)
    expires_at: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


live_guild_wars_cache = LiveGuildWarsCache()


async def get_live_guild_wars() -> list[LiveGuildWar]:
    """
    Return the live Guild Wars, fetched from Convoke at most once per cache period.

    `/war` autocomplete asks on every keystroke, from anyone in any server, so without the
    cache users could get SpellBot rate limited by Convoke. Concurrent callers wait for a
    single fetch. A failed fetch is remembered as "no wars" for a shorter time, so an outage
    isn't retried on every keystroke either.
    """
    cache = live_guild_wars_cache
    if monotonic() < cache.expires_at:
        return cache.wars
    async with cache.lock:
        if monotonic() < cache.expires_at:
            return cache.wars
        async with httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT_S)) as client:
            try:
                wars = await fetch_live_guild_wars(client)
                ttl_s = LIVE_GUILD_WARS_TTL_S
            except Exception as ex:
                add_span_error(ex)
                logger.exception(
                    "Failed to fetch live Convoke Guild Wars",
                    extra=Integration.CONVOKE.about(),
                )
                wars = []
                ttl_s = LIVE_GUILD_WARS_RETRY_S
        cache.wars = wars
        cache.expires_at = monotonic() + ttl_s
        return wars


async def resolve_live_guild_war(war_id: str) -> LiveGuildWar | None:
    wars = await get_live_guild_wars()
    for war in wars:
        if war["id"] == war_id or war["slug"] == war_id:
            return war
    return None


def roster_payload(
    players: list[PlayerDataDict],
    pins: dict[int, str] | None,
) -> dict[str, Any]:
    """Build the Discord players and their pins, which Convoke pairs up by list index."""
    payload: dict[str, Any] = {
        "discordPlayers": [{"id": str(p["xid"]), "name": p["name"]} for p in players],
    }
    if pins:
        payload["spellbotGamePins"] = [pins[p["xid"]] for p in players]
    return payload


def request_headers() -> dict[str, str]:
    return {
        "user-agent": USER_AGENT,
        "x-api-key": settings.CONVOKE_API_KEY or "",
    }


async def fetch_convoke_link(
    client: httpx.AsyncClient,
    game_data: GameData,
    pins: dict[int, str] | None,
) -> dict[str, Any]:
    name = f"SB{game_data.id}"
    sb_game_format = GameFormat(game_data.format)
    format = convoke_game_format(sb_game_format).value
    players = await services.games.player_convoke_data(game_data.id)
    game_language = "en"
    for supported_locale in SUPPORTED_LOCALES:
        if game_data.locale.startswith(supported_locale):
            game_language = supported_locale
            break
    payload: dict[str, Any] = {
        "isPublic": False,
        "name": name,
        "spellbotGameId": str(game_data.id),
        "seatLimit": game_data.seats,
        "format": format,
        "discordGuild": str(game_data.guild_xid),
        "discordChannel": str(game_data.channel_xid),
        **roster_payload(players, pins),
        "language": game_language,
    }
    if game_data.bracket != GameBracket.NONE.value:
        payload["bracketLevel"] = f"B{GameBracket(game_data.bracket).level}"
    # Convoke uses Bracket to indicate "pre-cons" and cEDH:
    if game_data.format == GameFormat.PRE_CONS.value:
        payload["bracketLevel"] = "PRECON"
    elif game_data.format == GameFormat.CEDH.value:
        payload["bracketLevel"] = "CEDH"
    if game_data.channel.competitive_mode:
        # Only sent when the channel opts in. Convoke defaults this to on for cEDH games, so
        # sending `False` for an opted-out channel would suppress that behavior.
        payload["competitiveMode"] = True
    if game_data.war_id:
        # Open seating: Convoke infers guild splits from who sits.
        payload["warId"] = game_data.war_id
    endpoint = f"{settings.CONVOKE_ROOT}/game/create-game"
    resp = await client.post(endpoint, json=payload, headers=request_headers())
    resp.raise_for_status()
    return resp.json()


def parse_convoke_guild(data: dict[str, Any]) -> tuple[str | None, str | None]:
    """
    Pick the advertisable Convoke guild out of a create-game response.

    Convoke includes the guild linked to the game's Discord server, when there is one. Anything
    malformed is ignored, as are invite-only guilds because players can't join those from a link.
    """
    guild = data.get("guild")
    if not isinstance(guild, dict) or guild.get("joinMode") == "invite":
        return None, None
    name, url = guild.get("name"), guild.get("url")
    if not isinstance(name, str) or not isinstance(url, str):
        return None, None
    if not name or len(name) > MAX_GUILD_NAME_LEN or len(url) > MAX_GUILD_URL_LEN:
        return None, None
    if not url.startswith("https://"):
        return None, None
    return name, url


async def generate_link(
    game_data: GameData,
    pins: dict[int, str] | None,
) -> GameLinkDetails:
    if not settings.CONVOKE_API_KEY:
        return GameLinkDetails()

    data = await request_with_retries(
        Integration.CONVOKE,
        lambda client: fetch_convoke_link(client, game_data, pins),
        attempts=RETRY_ATTEMPTS,
        timeout_s=TIMEOUT_S,
    )
    if not data:
        return GameLinkDetails()
    guild_name, guild_url = parse_convoke_guild(data)
    return GameLinkDetails(
        link=data["url"],
        password=data.get("password"),
        convoke_guild_name=guild_name,
        convoke_guild_url=guild_url,
    )


def convoke_game_id(game_link: str) -> str:
    """Convoke game links look like `https://www.convoke.games/en/play/<id>`."""
    return game_link.rstrip("/").rsplit("/", 1)[-1]


async def put_convoke_players(
    client: httpx.AsyncClient,
    game_data: GameData,
    pins: dict[int, str],
) -> None:
    assert game_data.game_link
    players = await services.games.player_convoke_data(game_data.id)
    game_id = convoke_game_id(game_data.game_link)
    endpoint = f"{settings.CONVOKE_ROOT}/game/{game_id}/spellbot-players"
    payload = roster_payload(players, pins)
    resp = await client.put(endpoint, json=payload, headers=request_headers())
    resp.raise_for_status()


async def update_players(game_data: GameData, pins: dict[int, str]) -> None:
    """
    Send Convoke the final roster and pins for a game whose link was created early.

    Guild War tables are opened on Convoke before the SpellBot queue fills, so the roster sent
    to create-game only has the players who had joined by then.
    """
    if not settings.CONVOKE_API_KEY or not game_data.game_link:
        return
    await request_with_retries(
        Integration.CONVOKE,
        lambda client: put_convoke_players(client, game_data, pins),
        attempts=RETRY_ATTEMPTS,
        timeout_s=TIMEOUT_S,
    )
