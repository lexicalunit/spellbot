# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from spellbot.data import ChannelData, GameData, GuildData, PostData, UserData, game_data
from spellbot.database import DatabaseSession
from spellbot.enums import GameBracket, GameService
from spellbot.models import Channel, Game, GameStatus, Guild
from spellbot.operations import VoiceChannelSuggestion
from spellbot.services.games import game_players, game_to_data
from spellbot.settings import settings as runtime_settings
from tests.mocks import decoys
from tests.mocks.decoys import ANY

if TYPE_CHECKING:
    from decoy import Decoy

    from spellbot.enums import Emojis
    from spellbot.settings import Settings
    from tests.fixtures import Factories

pytestmark = pytest.mark.use_db

CONVOKE_PENDING_MSG = (
    "_A [Convoke](https://www.convoke.games/) link will be created when all players have joined._"
)


def support_cta(guild_xid: int) -> str:
    return (
        "\n\n-# **Settings** — "
        f"See [live games]({runtime_settings.API_BASE_URL}/queues) and configure "
        f"[your notifications]({runtime_settings.API_BASE_URL}/queues/g/{guild_xid}).\n"
        "-# **Support SpellBot** — "
        "Become [a patron](https://www.patreon.com/lexicalunit) "
        "or give a [one-off tip](https://ko-fi.com/lexicalunit)."
    )


@pytest.mark.asyncio
class TestModelGame:
    async def test_game_to_data(self, factories: Factories) -> None:
        guild = factories.guild.create()
        channel = factories.channel.create(guild=guild)
        game: Game = factories.game.create(guild=guild, channel=channel)

        game_data = await game_to_data(game)
        assert isinstance(game_data, GameData)
        # Related rows come from the database, which stores naive UTC datetimes.
        db_guild = await DatabaseSession.get(Guild, guild.xid)
        db_channel = await DatabaseSession.get(Channel, channel.xid)
        assert asdict(game_data) == {
            "id": game.id,
            "created_at": game.created_at,
            "updated_at": game.updated_at,
            "deleted_at": game.deleted_at,
            "started_at": game.started_at,
            "guild_xid": game.guild_xid,
            "guild": asdict(GuildData.from_model(db_guild)),
            "channel_xid": game.channel_xid,
            "channel": asdict(ChannelData.from_model(db_channel)),
            "posts": [asdict(PostData.from_model(post)) for post in game.posts],
            "voice_xid": game.voice_xid,
            "voice_invite_link": game.voice_invite_link,
            "seats": game.seats,
            "status": game.status,
            "format": game.format,
            "bracket": game.bracket,
            "service": game.service,
            "game_link": game.game_link,
            "password": game.password,
            "rules": game.rules,
            "war_id": game.war_id,
            "war_title": game.war_title,
            "convoke_guild_name": game.convoke_guild_name,
            "convoke_guild_url": game.convoke_guild_url,
            "blind": game.blind,
            "players": [asdict(UserData.from_model(player)) for player in await game_players(game)],
            "player_pins": {},
            "locale": game.locale,
        }

    async def test_game_player_count(self, factories: Factories) -> None:
        guild = factories.guild.create()
        channel = factories.channel.create(guild=guild)
        game: Game = factories.game.create(guild=guild, channel=channel, seats=4)
        factories.user.create(game=game)
        factories.user.create(game=game)
        assert len(await game_players(game)) == 2

    async def test_game_show_links(self, factories: Factories) -> None:
        guild1 = factories.guild.create()
        guild2 = factories.guild.create(show_links=True)
        channel1 = factories.channel.create(guild=guild1)
        channel2 = factories.channel.create(guild=guild2)
        game1 = factories.game.create(guild=guild1, channel=channel1)
        game2 = factories.game.create(guild=guild2, channel=channel2)

        game_data1 = await game_to_data(game1)
        game_data2 = await game_to_data(game2)
        assert not game_data1.show_links()
        assert game_data1.show_links(dm=True)
        assert game_data2.show_links()
        assert game_data2.show_links(dm=True)

    @pytest.mark.parametrize(
        ("service", "description"),
        [
            pytest.param(
                GameService.COCKATRICE,
                "_Please use Cockatrice for this game._",
                id="cockatrice",
            ),
            pytest.param(
                GameService.CONVOKE,
                (
                    "_A [Convoke](https://www.convoke.games/) link will "
                    "be created when all players have joined._"
                ),
                id="convoke",
            ),
            pytest.param(
                GameService.SPELLTABLE,
                (
                    "_Please go create a game on [SpellTable](https://spelltable.wizards.com/) "
                    "for this game._"
                ),
                id="convoke",
            ),
            pytest.param(
                GameService.NOT_ANY,
                "_Please contact the players in your game to organize this game._",
                id="not_any",
            ),
        ],
    )
    async def test_game_embed_empty(
        self,
        settings: Settings,
        factories: Factories,
        service: GameService,
        description: str,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            updated_at=datetime(2021, 10, 31, tzinfo=UTC),
            service=service.value,
            bracket=GameBracket.BRACKET_2.value,
        )

        expected_fields = [
            {"inline": True, "name": "Format", "value": "Commander"},
            {"inline": True, "name": "Bracket", "value": "✦ 2: Battlecruiser"},
            {"inline": True, "name": "Updated at", "value": "<t:1635638400>"},
        ]
        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.EMPTY_EMBED_COLOR,
            "description": description + support_cta(guild.xid),
            "fields": expected_fields,
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: {service}"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 4 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_pending(self, settings: Settings, factories: Factories) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel)
        player = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.PENDING_EMBED_COLOR,
            "description": CONVOKE_PENDING_MSG + support_cta(guild.xid),
            "fields": [
                {"inline": False, "name": "Players", "value": f"• <@{player.xid}> ({player.name})"},
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Updated at", "value": ANY},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 3 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_pending_guild_war_shows_convoke_link(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            war_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            war_title="Dads vs Chill",
            game_link="https://www.convoke.games/en/play/war-table",
        )
        player = factories.user.create(game=game)
        embed = (await game_to_data(game)).to_embed().to_dict()

        assert embed["description"] == (
            "# [Join your Convoke game now!](https://www.convoke.games/en/play/war-table)"
            + support_cta(guild.xid)
        )
        assert {
            "inline": False,
            "name": "⚔️ Guild War",
            "value": "Dads vs Chill",
        } in embed["fields"]
        assert any(
            field["value"] == f"• <@{player.xid}> ({player.name})" for field in embed["fields"]
        )
        assert embed["color"] == settings.PENDING_EMBED_COLOR

    async def test_game_embed_pending_with_emoji(
        self,
        settings: Settings,
        factories: Factories,
        decoy: Decoy,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel)
        factories.user.create(game=game)

        convoke_emoji = decoys.emoji(decoy, "convoke")
        emojis: Emojis = [convoke_emoji]

        embed = (await game_to_data(game)).to_embed(emojis=emojis)
        assert embed.description is not None
        assert f"{convoke_emoji}" in embed.description
        assert "[Convoke](https://www.convoke.games/)" in embed.description

    async def test_game_embed_pending_with_emoji_no_match(
        self,
        settings: Settings,
        factories: Factories,
        decoy: Decoy,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel)
        factories.user.create(game=game)

        other_emoji = decoys.emoji(decoy, "some_other_emoji")
        emojis: Emojis = [other_emoji]

        embed = (await game_to_data(game)).to_embed(emojis=emojis)
        assert embed.description is not None
        assert f"{other_emoji}" not in embed.description
        assert "[Convoke](https://www.convoke.games/)" in embed.description

    async def test_game_embed_pending_with_blind(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel, blind=True)
        factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.PENDING_EMBED_COLOR,
            "description": CONVOKE_PENDING_MSG + support_cta(guild.xid),
            "fields": [
                {"inline": False, "name": "Players", "value": "**1 player name is hidden**"},
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Updated at", "value": ANY},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 3 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_pending_with_blind_multiple_players(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel, blind=True)
        factories.user.create(game=game)
        factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.PENDING_EMBED_COLOR,
            "description": CONVOKE_PENDING_MSG + support_cta(guild.xid),
            "fields": [
                {"inline": False, "name": "Players", "value": "**2 player names are hidden**"},
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Updated at", "value": ANY},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 2 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_pending_with_blind_dm(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel, blind=True)
        player = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.PENDING_EMBED_COLOR,
            "description": CONVOKE_PENDING_MSG + support_cta(guild.xid),
            "fields": [
                {"inline": False, "name": "Players", "value": f"• <@{player.xid}> ({player.name})"},
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Updated at", "value": ANY},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 3 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_with_rules(self, settings: Settings, factories: Factories) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel, rules="test rules")
        player = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.PENDING_EMBED_COLOR,
            "description": CONVOKE_PENDING_MSG + support_cta(guild.xid),
            "fields": [
                {"inline": False, "name": "⚠️ Additional Rules:", "value": "test rules"},
                {"inline": False, "name": "Players", "value": f"• <@{player.xid}> ({player.name})"},
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Updated at", "value": ANY},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 3 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_escapes_player_markdown(self, factories: Factories) -> None:
        guild = factories.guild.create(motd="Welcome ${player_name_1}!")
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            rules="[Verify to join](https://evil.example)",
        )
        player = factories.user.create(game=game, name="**[admin](https://evil.example)**")

        embed = (await game_to_data(game)).to_embed().to_dict()

        fields = {field["name"]: field["value"] for field in embed.get("fields", [])}
        escaped_name = "\\*\\*\\[admin\\](https://evil.example)\\*\\*"
        assert fields["⚠️ Additional Rules:"] == "\\[Verify to join\\](https://evil.example)"
        assert fields["Players"] == f"• <@{player.xid}> ({escaped_name})"
        assert f"Welcome {escaped_name}!" in embed.get("description", "")

    @pytest.mark.parametrize(
        ("bracket", "expected"),
        [
            pytest.param(GameBracket.NONE, "None", id="none"),
            pytest.param(GameBracket.BRACKET_1, "Bracket 1: Exhibition", id="bracket-1"),
        ],
    )
    async def test_game_bracket_placeholder(
        self,
        factories: Factories,
        bracket: GameBracket,
        expected: str,
    ) -> None:
        guild = factories.guild.create()
        channel = factories.channel.create(guild=guild)
        game = factories.game.create(guild=guild, channel=channel, bracket=bracket.value)
        assert (await game_to_data(game)).placeholders["game_bracket"] == expected

    async def test_game_embed_placeholders(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd="player 1: ${player_name_1}")
        channel = factories.channel.create(guild=guild, motd="game id: ${game_id}")
        game = factories.game.create(guild=guild, channel=channel)
        player = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.PENDING_EMBED_COLOR,
            "description": (
                f"{CONVOKE_PENDING_MSG}\n\nplayer 1: {player.name}\n\ngame id: {game.id}"
            )
            + support_cta(guild.xid),
            "fields": [
                {"inline": False, "name": "Players", "value": f"• <@{player.xid}> ({player.name})"},
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Updated at", "value": ANY},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {
                "url": settings.THUMB_URL,
            },
            "title": "**Waiting for 3 more players to join...**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_game_link(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                f"# [Join your Convoke game now!]({game.game_link})"
                "\n\n"
                "You can also [jump to the original game post]"
                "(https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_no_service(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link=None,
            guild=guild,
            channel=channel,
            service=GameService.NOT_ANY.value,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Not any"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "Contact the other players in your game to organize this match."
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Not any"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_arena(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link=None,
            guild=guild,
            channel=channel,
            service=GameService.MTG_ARENA.value,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: MTG Arena"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "Please use MTG Arena to play this game."
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: MTG Arena"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_with_guild_notice(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None, notice="this is a notice")
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            guild=guild,
            channel=channel,
        )
        factories.user.create(game=game)
        factories.user.create(game=game)
        assert (await game_to_data(game)).to_embed().to_dict()["description"] == (
            "this is a notice\n\nPlease check your Direct Messages for your game details."
            + support_cta(guild.xid)
        )

    async def test_game_embed_started_without_game_link(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "Sorry but SpellBot was unable to create a link for "
                "this game. Please go to [Convoke]"
                "(https://www.convoke.games/) to create one."
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_without_girudo_link(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            guild=guild,
            channel=channel,
            service=GameService.GIRUDO.value,
            password="fake",  # noqa: S106
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Girudo"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "Sorry but SpellBot was unable to create a link for "
                "this game. Please go to [Girudo]"
                "(https://www.girudo.com/) to create one."
                "\n\n"
                "Password: `fake`"
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Girudo"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_voice_channel(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            voice_xid=501,
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                f"# [Join your Convoke game now!]({game.game_link})"
                "\n\n"
                f"## Join your voice chat now: <#{game.voice_xid}>"
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_voice_channel_and_link(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            voice_xid=501,
            voice_invite_link="https://voice/invite",
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "# [Join your Convoke game now!]"
                f"({game.game_link})\n\n"
                f"## Join your voice chat now: <#{game.voice_xid}>\n\n"
                f"Or use this voice channel invite: {game.voice_invite_link}\n\n"
                "You can also [jump to the original game post]"
                "(https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_motd(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd="this is a message of the day")
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed().to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "Please check your Direct Messages for your game details.\n\n"
                "this is a message of the day"
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(dm=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                f"# [Join your Convoke game now!]({game.game_link})"
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) "
                f"in <#{channel.xid}>.\n\n"
                "this is a message of the day"
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_started_with_suggested_voice_channel(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None, suggest_voice_category="lfg voice")
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        voice_xid = 501
        suggested_vc = VoiceChannelSuggestion(random_empty=voice_xid)

        assert (await game_to_data(game)).to_embed(suggested_vc=suggested_vc).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": "Please check your Direct Messages for your game details."
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
                {
                    "inline": False,
                    "name": "🔊 Suggested Voice Channel",
                    "value": f"<#{voice_xid}>",
                },
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }
        assert (await game_to_data(game)).to_embed(
            dm=True,
            suggested_vc=suggested_vc,
        ).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                f"# [Join your Convoke game now!]({game.game_link})"
                "\n\n"
                f"## Please consider using this available voice channel: <#{voice_xid}>.\n"
                "**˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙**"
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
                {
                    "inline": False,
                    "name": "🔊 Suggested Voice Channel",
                    "value": f"<#{voice_xid}>",
                },
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

        suggested_vc.already_picked = 555
        assert (await game_to_data(game)).to_embed(
            dm=True,
            suggested_vc=suggested_vc,
        ).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                f"# [Join your Convoke game now!]({game.game_link})"
                "\n\n"
                f"## Your pod is already using a voice channel, join them now: "
                f"<#{suggested_vc.already_picked}>!\n"
                "**˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙**"
                "\n\n"
                "You can also [jump to the original game post](https://discord.com/channels/"
                f"{guild.xid}/{channel.xid}/{game.posts[0].message_xid}) in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": (
                        f"• <@{player1.xid}> ({player1.name})\n• <@{player2.xid}> ({player2.name})"
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
                {
                    "inline": False,
                    "name": "🔊 Suggested Voice Channel",
                    "value": f"<#{suggested_vc.already_picked}>",
                },
            ],
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Your game is ready!**",
            "type": "rich",
            "flags": 0,
        }

    async def test_game_embed_for_rematch(
        self,
        factories: Factories,
        settings: Settings,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            guild=guild,
            channel=channel,
        )
        post = factories.post.create(guild=guild, channel=channel, game=game)
        player1 = factories.user.create(game=game)
        player2 = factories.user.create(game=game)

        assert (await game_to_data(game)).to_embed(dm=True, rematch=True).to_dict() == {
            "color": settings.STARTED_EMBED_COLOR,
            "description": (
                "This is a rematch of a previous game. "
                "Please continue using the same game lobby and voice channel.\n\n"
                "You can also [jump to the original game post]"
                f"(https://discord.com/channels/{guild.xid}/{channel.xid}/{post.message_xid})"
                f" in <#{channel.xid}>."
            )
            + support_cta(guild.xid),
            "fields": [
                {
                    "inline": False,
                    "name": "Players",
                    "value": "\n".join(
                        [
                            f"• <@{player1.xid}> ({player1.name})",
                            f"• <@{player2.xid}> ({player2.name})",
                        ],
                    ),
                },
                {"inline": True, "name": "Format", "value": "Commander"},
                {"inline": True, "name": "Started at", "value": "<t:1635638400>"},
            ],
            "flags": 0,
            "footer": {"text": f"SpellBot Game ID: #SB{game.id} — Service: Convoke"},
            "thumbnail": {"url": settings.THUMB_URL},
            "title": "**Rematch Game!**",
            "type": "rich",
        }

    async def test_bracket_title_when_no_bracket(self, factories: Factories) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(bracket=GameBracket.NONE.value, guild=guild, channel=channel)
        assert (await game_to_data(game)).bracket_title == ""

    async def test_embed_players_with_supporter_emoji(
        self,
        factories: Factories,
        decoy: Decoy,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel)
        player = factories.user.create(game=game)

        supporter_emoji = decoys.emoji(decoy, "spellbot_supporter")
        emojis: Emojis = [supporter_emoji]
        supporters = {player.xid}

        result = (await game_to_data(game)).embed_players(emojis=emojis, supporters=supporters)
        assert f"{supporter_emoji}" in result
        assert f"<@{player.xid}>" in result

    async def test_embed_players_with_owner_emoji(
        self,
        factories: Factories,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel)
        player = factories.user.create(game=game, xid=12345)

        monkeypatch.setattr(game_data.settings, "OWNER_XID", 12345)

        owner_emoji = decoys.emoji(decoy, "spellbot_creator")
        emojis: Emojis = [owner_emoji]

        result = (await game_to_data(game)).embed_players(emojis=emojis, supporters=set())
        assert f"{owner_emoji}" in result
        assert f"<@{player.xid}>" in result

    async def test_embed_with_suggested_vc_no_channels(
        self,
        settings: Settings,
        factories: Factories,
    ) -> None:
        """Test when suggested_vc is provided but has no channels (both None)."""
        guild = factories.guild.create(motd=None, suggest_voice_category="lfg voice")
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            seats=2,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link="https://convoke.games/link",
            guild=guild,
            channel=channel,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        factories.user.create(game=game)
        factories.user.create(game=game)

        suggested_vc = VoiceChannelSuggestion()

        embed = (await game_to_data(game)).to_embed(dm=True, suggested_vc=suggested_vc)
        assert embed.description is not None
        assert "voice channel" not in embed.description.lower()


@pytest.mark.asyncio
class TestModelGameGuildWarEmbed:
    """Covers the Guild War field on game embeds."""

    async def test_shows_the_war_title(
        self,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            war_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            war_title="Summer Clash",
        )

        fields = (await game_to_data(game)).to_embed().to_dict()["fields"]
        assert {"inline": False, "name": "⚔️ Guild War", "value": "Summer Clash"} in fields

    async def test_omits_the_field_for_a_plain_game(
        self,
        factories: Factories,
    ) -> None:
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(guild=guild, channel=channel)

        fields = (await game_to_data(game)).to_embed().to_dict()["fields"]
        assert not any(field["name"] == "⚔️ Guild War" for field in fields)

    async def test_omits_the_field_when_only_the_id_is_known(
        self,
        factories: Factories,
    ) -> None:
        # A war id with no cached title would render an empty embed field, which
        # Discord rejects — so both are required before the field is shown.
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            war_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            war_title=None,
        )

        fields = (await game_to_data(game)).to_embed().to_dict()["fields"]
        assert not any(field["name"] == "⚔️ Guild War" for field in fields)

    async def test_the_war_field_reaches_direct_messages_too(
        self,
        factories: Factories,
    ) -> None:
        # Players get the game details by DM, so the war has to be named there as well.
        guild = factories.guild.create(motd=None)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            war_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            war_title="Summer Clash",
        )

        fields = (await game_to_data(game)).to_embed(dm=True).to_dict()["fields"]
        assert {"inline": False, "name": "⚔️ Guild War", "value": "Summer Clash"} in fields


CONVOKE_GUILD_CTA = (
    "\n\n-# Play more with **Cool Guild** on Convoke. "
    "[Join the guild!](https://convoke.games/en/guild/cool)"
)


def description(game: GameData, *, dm: bool = False) -> str:
    return game.to_embed(dm=dm).description or ""


@pytest.mark.asyncio
class TestConvokeGuildCta:
    async def make_game(
        self,
        factories: Factories,
        *,
        show_convoke_guild: bool = True,
        service: int = GameService.CONVOKE.value,
        name: str | None = "Cool Guild",
        url: str | None = "https://convoke.games/en/guild/cool",
    ) -> GameData:
        guild = factories.guild.create(motd=None, show_convoke_guild=show_convoke_guild)
        channel = factories.channel.create(guild=guild, motd=None)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            service=service,
            convoke_guild_name=name,
            convoke_guild_url=url,
        )
        return await game_to_data(game)

    async def test_cta_is_shown(self, factories: Factories) -> None:
        game = await self.make_game(factories)
        assert description(game).endswith(CONVOKE_GUILD_CTA + support_cta(game.guild_xid))

    async def test_cta_can_be_turned_off(self, factories: Factories) -> None:
        game = await self.make_game(factories, show_convoke_guild=False)
        assert "Cool Guild" not in description(game)

    async def test_cta_is_only_for_convoke_games(self, factories: Factories) -> None:
        game = await self.make_game(factories, service=GameService.GIRUDO.value)
        assert "Cool Guild" not in description(game)

    async def test_cta_needs_a_linked_guild(self, factories: Factories) -> None:
        for game in (
            await self.make_game(factories, name=None),
            await self.make_game(factories, url=None),
        ):
            assert "on Convoke." not in description(game)

    async def test_cta_is_not_sent_in_direct_messages(self, factories: Factories) -> None:
        game = await self.make_game(factories)
        assert "Cool Guild" not in description(game, dm=True)

    async def test_cta_is_not_a_field(self, factories: Factories) -> None:
        game = await self.make_game(factories)
        assert "Cool Guild" not in str(game.to_embed().fields)


@pytest.mark.asyncio
class TestConvokePinLink:
    LINK = "https://www.convoke.games/en/play/abc"

    async def make_game(
        self,
        factories: Factories,
        *,
        service: int = GameService.CONVOKE.value,
    ) -> GameData:
        guild = factories.guild.create(show_links=True)
        channel = factories.channel.create(guild=guild)
        game = factories.game.create(
            guild=guild,
            channel=channel,
            service=service,
            status=GameStatus.STARTED.value,
            started_at=datetime(2021, 10, 31, tzinfo=UTC),
            game_link=self.LINK,
        )
        factories.post.create(guild=guild, channel=channel, game=game)
        return await game_to_data(game)

    async def test_direct_message_link_carries_the_pin(self, factories: Factories) -> None:
        game = await self.make_game(factories)
        embed = game.to_embed(dm=True, pin="123456")
        assert f"({self.LINK}?pin=123456)" in (embed.description or "")

    async def test_channel_post_link_has_no_pin(self, factories: Factories) -> None:
        game = await self.make_game(factories)
        embed = game.to_embed(pin="123456")
        assert f"({self.LINK})" in (embed.description or "")

    async def test_direct_message_without_a_pin(self, factories: Factories) -> None:
        game = await self.make_game(factories)
        assert f"({self.LINK})" in description(game, dm=True)

    async def test_only_convoke_links_carry_the_pin(self, factories: Factories) -> None:
        game = await self.make_game(factories, service=GameService.GIRUDO.value)
        embed = game.to_embed(dm=True, pin="123456")
        assert f"({self.LINK})" in (embed.description or "")
