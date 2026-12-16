# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from spellbot.data import GameLinkDetails
from spellbot.enums import COMMANDER_FORMATS, VALID_BRACKETS, GameBracket, GameFormat, GameService
from spellbot.integrations.http_errors import USER_AGENT, Integration, request_with_retries
from spellbot.settings import settings

if TYPE_CHECKING:
    import httpx

    from spellbot.data import GameData

logger = logging.getLogger(__name__)

RETRY_ATTEMPTS = 2
TIMEOUT_S = 3
MIN_PLAYERS = 2
MAX_PLAYERS = GameService.EDHPLAY.max_seats
MAX_BRACKET = 4
LANGUAGES = frozenset({"en", "es", "it", "de", "fr", "pt", "nl", "ja"})

# EDHPlay's room formats for the SpellBot formats it can host. Formats missing here get no link.
EDHPLAY_FORMATS: dict[GameFormat, str] = {
    **dict.fromkeys(COMMANDER_FORMATS, "commander"),
    GameFormat.PLANECHASE: "commander",
    GameFormat.ARCHENEMY: "commander",
    GameFormat.DUEL_COMMANDER: "commander",
    GameFormat.PAUPER_EDH: "paupercommander",
    GameFormat.BRAWL_TWO_PLAYER: "brawl",
    GameFormat.BRAWL_MULTIPLAYER: "brawl",
    GameFormat.STANDARD: "standard",
    GameFormat.MODERN: "modern",
    GameFormat.PIONEER: "pioneer",
    GameFormat.PAUPER: "pauper",
    GameFormat.LEGACY: "legacy",
    GameFormat.VINTAGE: "vintage",
}


def edhplay_bracket(bracket: int) -> int | None:
    """Return EDHPlay's bracket for a game's bracket; EDHPlay has brackets 1 through 4 only."""
    level = GameBracket(bracket).level if bracket in VALID_BRACKETS else 0
    return level if 1 <= level <= MAX_BRACKET else None


def edhplay_language(locale: str) -> str | None:
    language = locale.partition("-")[0].lower()
    return language if language in LANGUAGES else None


def edhplay_room(game_data: GameData) -> dict[str, Any] | None:
    """Return the room EDHPlay should open for this game, or None if EDHPlay can't host it."""
    room_format = EDHPLAY_FORMATS.get(GameFormat(game_data.format))
    if room_format is None:
        return None
    room: dict[str, Any] = {
        "external_id": f"spellbot:{game_data.id}",
        "format": room_format,
        "max_players": max(MIN_PLAYERS, min(game_data.seats, MAX_PLAYERS)),
    }
    if (bracket := edhplay_bracket(game_data.bracket)) is not None:
        room["bracket"] = bracket
    if (language := edhplay_language(game_data.locale)) is not None:
        room["languages"] = [language]
    return room


async def fetch_edhplay_room(client: httpx.AsyncClient, room: dict[str, Any]) -> dict[str, Any]:
    headers = {
        "user-agent": USER_AGENT,
        "Authorization": f"Bearer {settings.EDHPLAY_API_KEY}",
    }
    resp = await client.post(settings.EDHPLAY_CREATE, json=room, headers=headers)
    resp.raise_for_status()
    return resp.json()


async def generate_link(game_data: GameData) -> GameLinkDetails:
    if not settings.EDHPLAY_API_KEY:
        return GameLinkDetails()
    room = edhplay_room(game_data)
    if room is None:
        logger.info("EDHPlay can't host format %s", GameFormat(game_data.format))
        return GameLinkDetails()
    data = await request_with_retries(
        Integration.EDHPLAY,
        lambda client: fetch_edhplay_room(client, room),
        attempts=RETRY_ATTEMPTS,
        timeout_s=TIMEOUT_S,
    )
    return GameLinkDetails(data["join_url"]) if data and data.get("join_url") else GameLinkDetails()
