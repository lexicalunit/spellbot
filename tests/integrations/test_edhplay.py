# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import httpx
import pytest

import spellbot.integrations.edhplay as edhplay_module
from spellbot.data import GameLinkDetails
from spellbot.enums import GameBracket, GameFormat
from spellbot.integrations import http_errors
from spellbot.integrations.edhplay import edhplay_room, fetch_edhplay_room, generate_link
from tests.mocks import create_mock_game, decoys
from tests.mocks.http import client_for, in_order, serve_httpx

if TYPE_CHECKING:
    from tests.fixtures import Stub

CREATE_URL = "https://api.edhplay.test/api/v1/partner/rooms"
JOIN_URL = "https://edhplay.com/games/7b6c0c1e-2f39-4a51-9e43-2c4b3f1d0a55/play"


@pytest.fixture(autouse=True)
def edhplay_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(edhplay_module.settings, "EDHPLAY_API_KEY", "test_key")
    monkeypatch.setattr(edhplay_module.settings, "EDHPLAY_CREATE", CREATE_URL)


def created(join_url: str | None) -> httpx.Response:
    return httpx.Response(201, json={"join_url": join_url} if join_url else {})


class TestEdhplayRoom:
    def test_commander_game(self) -> None:
        game = create_mock_game(game_id=42, bracket=GameBracket.BRACKET_3.value, locale="es-ES")
        assert edhplay_room(game) == {
            "external_id": "spellbot:42",
            "format": "commander",
            "max_players": 4,
            "bracket": 3,
            "languages": ["es"],
        }

    def test_bracket_5_and_no_bracket_send_none(self) -> None:
        for bracket in (GameBracket.BRACKET_5, GameBracket.NONE):
            room = edhplay_room(create_mock_game(bracket=bracket.value))
            assert room is not None
            assert "bracket" not in room

    def test_unsupported_language_is_left_out(self) -> None:
        room = edhplay_room(create_mock_game(locale="ko"))
        assert room is not None
        assert "languages" not in room

    @pytest.mark.parametrize(
        ("game_format", "room_format"),
        [
            pytest.param(GameFormat.CEDH, "commander", id="cedh"),
            pytest.param(GameFormat.PRE_CONS, "commander", id="precons"),
            pytest.param(GameFormat.PAUPER_EDH, "paupercommander", id="pauper-edh"),
            pytest.param(GameFormat.BRAWL_MULTIPLAYER, "brawl", id="brawl"),
            pytest.param(GameFormat.MODERN, "modern", id="modern"),
        ],
    )
    def test_maps_formats(self, game_format: GameFormat, room_format: str) -> None:
        room = edhplay_room(create_mock_game(game_format=game_format.value))
        assert room is not None
        assert room["format"] == room_format

    def test_formats_edhplay_cannot_host_get_no_room(self) -> None:
        for game_format in (GameFormat.TWO_HEADED_GIANT, GameFormat.SEALED, GameFormat.OATHBREAKER):
            assert edhplay_room(create_mock_game(game_format=game_format.value)) is None

    def test_seats_are_clamped_to_edhplay_tables(self) -> None:
        big = edhplay_room(create_mock_game(seats=8))
        small = edhplay_room(create_mock_game(seats=1))
        assert big is not None
        assert small is not None
        assert big["max_players"] == edhplay_module.MAX_PLAYERS
        assert small["max_players"] == edhplay_module.MIN_PLAYERS


@pytest.mark.asyncio
class TestFetchEdhplayRoom:
    async def test_posts_the_room_with_the_key(self) -> None:
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return created(JOIN_URL)

        room = {"external_id": "spellbot:1", "format": "commander", "max_players": 4}
        result = await fetch_edhplay_room(client_for(respond), room)

        assert result == {"join_url": JOIN_URL}
        [request] = requests
        assert str(request.url) == CREATE_URL
        assert request.headers["Authorization"] == "Bearer test_key"
        assert json.loads(request.content) == room


@pytest.mark.asyncio
class TestGenerateLink:
    async def test_generate_link_no_api_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(edhplay_module.settings, "EDHPLAY_API_KEY", "")
        assert await generate_link(create_mock_game(game_id=1)) == GameLinkDetails()

    async def test_generate_link_success(self, monkeypatch: pytest.MonkeyPatch) -> None:
        serve_httpx(monkeypatch, in_order(created(JOIN_URL)))
        assert await generate_link(create_mock_game(game_id=1)) == GameLinkDetails(JOIN_URL)

    async def test_generate_link_skips_formats_edhplay_cannot_host(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            edhplay_module,
            "fetch_edhplay_room",
            decoys.async_raising(AssertionError("an unhostable format makes no request")),
        )
        game = create_mock_game(game_format=GameFormat.TWO_HEADED_GIANT.value)
        assert await generate_link(game) == GameLinkDetails()

    async def test_generate_link_retries_on_failure_then_succeeds(
        self,
        monkeypatch: pytest.MonkeyPatch,
        stub: Stub,
    ) -> None:
        stub(http_errors, "add_span_error")
        requests = serve_httpx(monkeypatch, in_order(httpx.ConnectError, created(JOIN_URL)))

        assert await generate_link(create_mock_game(game_id=1)) == GameLinkDetails(JOIN_URL)
        assert len(requests) == 2

    async def test_generate_link_does_not_retry_a_rejected_request(
        self,
        monkeypatch: pytest.MonkeyPatch,
        stub: Stub,
    ) -> None:
        stub(http_errors, "add_span_error")
        rejected = httpx.Response(422, json={"detail": "bad format"})
        requests = serve_httpx(monkeypatch, in_order(rejected))

        assert await generate_link(create_mock_game(game_id=1)) == GameLinkDetails()
        assert len(requests) == 1

    async def test_generate_link_fails_after_all_retries(
        self,
        monkeypatch: pytest.MonkeyPatch,
        stub: Stub,
    ) -> None:
        stub(http_errors, "add_span_error")
        attempts = [httpx.ConnectError] * edhplay_module.RETRY_ATTEMPTS
        requests = serve_httpx(monkeypatch, in_order(*attempts))

        assert await generate_link(create_mock_game(game_id=1)) == GameLinkDetails()
        assert len(requests) == edhplay_module.RETRY_ATTEMPTS

    async def test_generate_link_without_join_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        serve_httpx(monkeypatch, in_order(created(None)))
        assert await generate_link(create_mock_game(game_id=1)) == GameLinkDetails()
