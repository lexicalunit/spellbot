# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import discord
from ddtrace.trace import tracer

from spellbot.enums import GameBracket, GameFormat, GameService
from spellbot.i18n import t
from spellbot.metrics import tag_span
from spellbot.models import GameStatus
from spellbot.settings import settings
from spellbot.utils import escape_markdown

if TYPE_CHECKING:
    from datetime import datetime

    from spellbot.data import ChannelData, GuildData, PostData, UserData
    from spellbot.enums import Emojis
    from spellbot.models import Game
    from spellbot.operations import VoiceChannelSuggestion

HR = "**˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙ॱ⋅.˳.⋅ॱ˙**"


@dataclass
class GameData:
    id: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    deleted_at: datetime | None
    guild_xid: int
    guild: GuildData
    channel_xid: int
    channel: ChannelData
    voice_xid: int | None
    voice_invite_link: str | None
    seats: int
    status: int
    format: int
    bracket: int
    service: int
    game_link: str | None
    password: str | None
    rules: str | None
    war_id: str | None
    war_title: str | None
    blind: bool
    players: list[UserData] = field(default_factory=list)
    posts: list[PostData] = field(default_factory=list)
    player_pins: dict[int, str | None] = field(default_factory=dict)
    locale: str = "en"
    convoke_guild_name: str | None = None
    convoke_guild_url: str | None = None

    @classmethod
    def from_model(
        cls,
        model: Game,
        *,
        guild: GuildData,
        channel: ChannelData,
        posts: list[PostData],
        players: list[UserData],
        player_pins: dict[int, str | None],
    ) -> GameData:
        """Build from a game row plus its related rows, which `services.games` loads."""
        return cls(
            id=model.id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            started_at=model.started_at,
            deleted_at=model.deleted_at,
            guild_xid=model.guild_xid,
            guild=guild,
            channel_xid=model.channel_xid,
            channel=channel,
            posts=posts,
            voice_xid=model.voice_xid,
            voice_invite_link=model.voice_invite_link,
            seats=model.seats,
            status=model.status,
            format=model.format,
            bracket=model.bracket,
            service=model.service,
            game_link=model.game_link,
            password=model.password,
            rules=model.rules,
            war_id=model.war_id,
            war_title=model.war_title,
            convoke_guild_name=model.convoke_guild_name,
            convoke_guild_url=model.convoke_guild_url,
            blind=model.blind,
            locale=model.locale,
            players=players,
            player_pins=player_pins,
        )

    @property
    def convoke_table_open(self) -> bool:
        """
        Whether this is a pending Guild War game whose Convoke table is already open.

        Players can sit at that table straight from Convoke, so the game may be played even
        though it never fills here. It's never abandoned: when SpellBot stops taking players
        for it, its posts keep linking to the table instead.
        """
        return bool(self.war_id and self.game_link and not self.started_at)

    @property
    def placeholders(self) -> dict[str, str]:
        game_start = f"<t:{self.started_at_timestamp}>" if self.started_at else "pending"
        placeholders = {
            "game_id": str(self.id),
            "game_format": self.format_name,
            "game_bracket": self.bracket_name,
            "game_start": game_start,
        }
        for i, player in enumerate(self.players):
            placeholders[f"player_name_{i + 1}"] = escape_markdown(player.name)
        return placeholders

    def apply_placeholders(self, placeholders: dict[str, str], text: str) -> str:
        for k, v in placeholders.items():
            text = text.replace(f"${{{k}}}", v)
        return text

    @property
    def started_at_timestamp(self) -> int:
        assert self.started_at is not None
        return int(self.started_at.replace(tzinfo=UTC).timestamp())

    @property
    def updated_at_timestamp(self) -> int:
        assert self.updated_at is not None
        return int(self.updated_at.replace(tzinfo=UTC).timestamp())

    @property
    def format_name(self) -> str:
        return str(GameFormat(self.format))

    def embed_title(self, locale: str | None = None) -> str:
        locale = locale or self.locale
        if self.status == GameStatus.STARTED.value:
            return t("game.title.ready", locale=locale)
        remaining = self.seats - len(self.players)
        return t("game.title.waiting", locale=locale, count=remaining)

    @property
    def jump_links(self) -> dict[int, str]:
        return {post.guild_xid: post.jump_link for post in self.posts}

    @property
    def bracket_name(self) -> str:
        return str(GameBracket(self.bracket))

    @property
    def bracket_title(self) -> str:
        bracket = GameBracket(self.bracket)
        if bracket is GameBracket.NONE:
            return ""
        return f"{bracket.icon} {bracket.short_title}"

    @property
    def fully_seated(self) -> bool:
        return len(self.players) == self.seats

    @tracer.wrap()
    def embed_description(
        self,
        *,
        dm: bool = False,
        suggested_vc: VoiceChannelSuggestion | None = None,
        rematch: bool = False,
        emojis: Emojis | None = None,
        locale: str | None = None,
        pin: str | None = None,
    ) -> str:
        locale = locale or self.locale
        tag_span(
            game_id=self.id,
            dm=dm,
            already_picked=suggested_vc.already_picked if suggested_vc else None,
            random_empty=suggested_vc.random_empty if suggested_vc else None,
        )

        effective_service = GameService(int(self.service))
        parts: list[str] = []
        if self.guild.notice:
            parts.append(f"{self.guild.notice}")
        parts.append(
            self.embed_description_link_info(
                effective_service,
                dm,
                rematch,
                emojis,
                locale,
                pin=pin,
            ),
        )
        parts.extend(self.embed_description_extras(dm, suggested_vc, locale))
        parts.extend(self.embed_motd())
        parts.extend(self.embed_convoke_guild(effective_service, dm, locale))
        parts.append(f"{self.embed_settings(locale)}\n{self.embed_support(locale)}")
        return "\n\n".join(parts)

    def embed_convoke_guild(
        self,
        effective_service: GameService,
        dm: bool,
        locale: str | None = None,
    ) -> list[str]:
        """Advertise the Convoke guild linked to this Discord server, when there is one."""
        if (
            dm
            or effective_service != GameService.CONVOKE
            or not self.guild.show_convoke_guild
            or not self.convoke_guild_name
            or not self.convoke_guild_url
        ):
            return []
        locale = locale or self.locale
        return [
            "-# "
            + t(
                "game.field.convoke_guild",
                locale=locale,
                name=self.convoke_guild_name,
                url=self.convoke_guild_url,
            ),
        ]

    def embed_settings(self, locale: str | None = None) -> str:
        locale = locale or self.locale
        return f"-# **{t('game.field.settings', locale=locale)}** — " + t(
            "game.field.settings_text",
            locale=locale,
            queues=f"{settings.API_BASE_URL}/queues",
            notify=f"{settings.API_BASE_URL}/queues/g/{self.guild_xid}",
        )

    def embed_support(self, locale: str | None = None) -> str:
        locale = locale or self.locale
        return f"-# **{t('game.field.support', locale=locale)}** — " + t(
            "game.field.support_text",
            locale=locale,
            subscribe=settings.SUBSCRIBE_LINK,
            donate=settings.DONATE_LINK,
        )

    @tracer.wrap()
    def to_embed(
        self,
        *,
        dm: bool = False,
        suggested_vc: VoiceChannelSuggestion | None = None,
        rematch: bool = False,
        emojis: Emojis | None = None,
        supporters: set[int] | None = None,
        locale_override: str | None = None,
        pin: str | None = None,
    ) -> discord.Embed:
        locale = locale_override or self.locale
        emojis = emojis or []
        title = t("game.title.rematch", locale=locale) if rematch else self.embed_title(locale)
        embed = discord.Embed(title=title)
        embed.set_thumbnail(url=settings.thumb(self.guild_xid))
        embed.description = self.embed_description(
            dm=dm,
            suggested_vc=suggested_vc,
            rematch=rematch,
            emojis=emojis,
            locale=locale,
            pin=pin,
        )
        if self.rules:
            embed.add_field(
                name=t("game.field.rules", locale=locale),
                value=escape_markdown(self.rules),
                inline=False,
            )
        if self.war_id and self.war_title:
            embed.add_field(
                name=t("game.field.guild_war", locale=locale),
                value=escape_markdown(self.war_title),
                inline=False,
            )
        if self.blind and not dm:
            joined = len(self.players)
            embed.add_field(
                name=t("game.field.players", locale=locale),
                value=t("game.field.players_hidden", locale=locale, count=joined),
                inline=False,
            )
        elif self.players:
            players_value = self.embed_players(emojis, supporters)
            embed.add_field(
                name=t("game.field.players", locale=locale),
                value=players_value,
                inline=False,
            )
        embed.add_field(name=t("game.field.format", locale=locale), value=self.format_name)
        if self.bracket != GameBracket.NONE.value:
            embed.add_field(name=t("game.field.bracket", locale=locale), value=self.bracket_title)
        timestamp_field = (
            (t("game.field.started_at", locale=locale), f"<t:{self.started_at_timestamp}>")
            if self.started_at
            else (t("game.field.updated_at", locale=locale), f"<t:{self.updated_at_timestamp}>")
        )
        embed.add_field(name=timestamp_field[0], value=timestamp_field[1])
        if self.players:
            embed.color = (
                discord.Color(settings.STARTED_EMBED_COLOR)
                if self.started_at
                else discord.Color(settings.PENDING_EMBED_COLOR)
            )
        else:
            embed.color = discord.Color(settings.EMPTY_EMBED_COLOR)
        if suggested_vc and (vc_xid := suggested_vc.get()):
            embed.add_field(
                name=t("game.field.voice_channel", locale=locale),
                value=f"<#{vc_xid}>",
                inline=False,
            )
        embed.set_footer(text=self.embed_footer(locale))
        return embed

    def show_links(self, dm: bool = False) -> bool:
        return True if dm else self.guild.show_links

    def embed_motd(self) -> list[str]:
        placeholders = self.placeholders
        parts: list[str] = []
        if self.guild.motd:
            parts.append(f"{self.apply_placeholders(placeholders, self.guild.motd)}")
        if self.channel.motd:
            parts.append(f"{self.apply_placeholders(placeholders, self.channel.motd)}")
        return parts

    def embed_description_link_info(
        self,
        effective_service: GameService,
        dm: bool,
        rematch: bool,
        emojis: Emojis | None = None,
        locale: str | None = None,
        *,
        pin: str | None = None,
    ) -> str:
        locale = locale or self.locale
        if self.status != GameStatus.STARTED.value:
            # Guild War tables open on Convoke immediately so the other guild can sit.
            if self.war_id and self.game_link:
                return t(
                    "game.description.join_link",
                    locale=locale,
                    service=str(effective_service),
                    link=self.game_link,
                )
            return effective_service.get_pending_msg(locale, emojis)
        if not self.show_links(dm):
            return t("game.description.check_dm", locale=locale)
        if rematch:
            return t("game.description.rematch_info", locale=locale)
        if self.game_link:
            link = self.game_link
            if dm and pin and effective_service == GameService.CONVOKE:
                link = f"{link}?{urlencode({'pin': pin})}"
            return t(
                "game.description.join_link",
                locale=locale,
                service=str(effective_service),
                link=link,
            )
        if effective_service.fallback_url:
            return t(
                "game.description.link_error",
                locale=locale,
                service=str(effective_service),
                url=effective_service.fallback_url,
            )
        if effective_service.value != GameService.NOT_ANY.value:
            return t(
                "game.description.use_service",
                locale=locale,
                service=str(effective_service),
            )
        return t("game.description.contact_players", locale=locale)

    def embed_description_extras(
        self,
        dm: bool,
        suggested_vc: VoiceChannelSuggestion | None,
        locale: str | None = None,
    ) -> list[str]:
        locale = locale or self.locale
        if self.status != GameStatus.STARTED.value:
            return []
        parts: list[str] = []
        if self.show_links(dm):
            if self.password:
                parts.append(t("game.description.password", locale=locale, password=self.password))
            if self.voice_xid:
                parts.append(
                    t("game.description.voice_chat", locale=locale, channel_id=self.voice_xid),
                )
            if self.voice_invite_link:
                parts.append(
                    t(
                        "game.description.voice_invite",
                        locale=locale,
                        invite=self.voice_invite_link,
                    ),
                )
            if suggested_vc:
                if suggested_vc.already_picked is not None:
                    parts.append(
                        t(
                            "game.description.voice_already_picked",
                            locale=locale,
                            channel_id=suggested_vc.already_picked,
                        )
                        + f"\n{HR}",
                    )
                elif suggested_vc.random_empty is not None:
                    parts.append(
                        t(
                            "game.description.voice_available",
                            locale=locale,
                            channel_id=suggested_vc.random_empty,
                        )
                        + f"\n{HR}",
                    )
        if dm:
            jump_link = next(iter(self.jump_links.values()))
            parts.append(
                t(
                    "game.description.jump_to_post",
                    locale=locale,
                    link=jump_link,
                    channel_id=self.channel_xid,
                ),
            )
        return parts

    def embed_players(
        self,
        emojis: Emojis | None = None,
        supporters: set[int] | None = None,
    ) -> str:
        emojis = emojis or []
        supporters = supporters or set()

        supporter_emoji = next((e for e in emojis if e.name == "spellbot_supporter"), None)
        owner_emoji = next((e for e in emojis if e.name == "spellbot_creator"), None)

        def emoji(xid: int) -> str:
            if supporter_emoji and xid in supporters:
                return f"{supporter_emoji} "
            if owner_emoji and settings.OWNER_XID and xid == settings.OWNER_XID:
                return f"{owner_emoji} "
            return ""

        player_parts: list[tuple[int, str, str]] = [
            (
                player.xid,
                escape_markdown(player.name),
                emoji(player.xid),
            )
            for player in self.players
        ]
        player_strs: list[str] = [
            f"• {parts[2]}<@{parts[0]}> ({parts[1]})" for parts in sorted(player_parts)
        ]
        return "\n".join(player_strs)

    def embed_footer(self, locale: str | None = None) -> str:
        locale = locale or self.locale
        return t(
            "game.footer",
            locale=locale,
            game_id=self.id,
            service=str(GameService(self.service)),
        )


@dataclass
class GameLinkDetails:
    link: str | None = None
    password: str | None = None
    convoke_guild_name: str | None = None
    convoke_guild_url: str | None = None
