# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from discord import Object
from pydantic import computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from spellbot.branding import get_thumb_url

from .environment import running_in_pytest

if TYPE_CHECKING:
    from discord.abc import Snowflake


def psycopg_url(url: str) -> str:
    """Return the database URL with the psycopg 3 driver SQLAlchemy needs."""
    # SQLAlchemy 1.4.x removed support for the postgres:// URI scheme
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    # Ensure that we're asking for the psycopg3+ driver (and not psycopg2)
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        validate_default=True,
    )

    # Content URLs
    CONTENT_ROOT: str = "https://raw.githubusercontent.com/lexicalunit"
    SUBSCRIBE_LINK: str = "https://www.patreon.com/lexicalunit"
    DONATE_LINK: str = "https://ko-fi.com/lexicalunit"

    # Application
    BOT_TOKEN: str | None = None
    BOT_APPLICATION_ID: str | None = None
    PORT: int = 3008
    HOST: str = "localhost"
    DEBUG_GUILD: str | None = None
    API_BASE_URL: str = "http://localhost:3008"
    # Number of proxies in front of the web server that append to `X-Forwarded-For`
    # (1 for the AWS ALB in production). The client IP is that many entries from the
    # right; anything further left was sent by the client and can't be trusted.
    TRUSTED_PROXY_HOPS: int = 0
    OWNER_XID: int | None = None
    SECRET_TOKEN: str | None = None
    CHECK_SIGNATURE: bool = True

    # Admin dashboard (Discord OAuth2)
    BOT_CLIENT_SECRET: str | None = None
    SESSION_SECRET_KEY: str | None = None

    # Logging
    LOG_LEVEL: str = "INFO"

    # Runtime
    DISABLE_UVLOOP: bool = False

    # Datadog
    DD_API_KEY: str | None = None
    DD_APP_KEY: str | None = None
    DD_TRACE_ENABLED: bool = True
    DD_ENV: str = "dev"

    # Database
    #
    # These pool limits are PER PROCESS, not per deployment. Production runs one
    # `spellbot` bot process plus `WORKERS` gunicorn workers (see `scripts/start.sh`),
    # and each one builds its own `AsyncEngine` with its own pool. Total connections
    # to Aurora are therefore `(1 + WORKERS) * (POOL_SIZE + POOL_MAX_OVERFLOW)`, so
    # raising these values multiplies across every process. At 4 workers that is
    # 5 * (5 + 10) = 75 connections worst case, against a measured steady-state load
    # of well under one active session.
    DATABASE_URL: str | None = None
    DATABASE_POOL_SIZE: int = 5
    DATABASE_POOL_MAX_OVERFLOW: int = 10
    DATABASE_POOL_RECYCLE_S: int = 1800
    DATABASE_ECHO: bool = False
    # A SELECT-only role for the owner's SQL console (see DATABASE.md). Unset turns it off.
    SQL_CONSOLE_DATABASE_URL: str | None = None

    # Cache
    REDIS_URL: str | None = None

    # Convoke
    CONVOKE_ROOT: str = "https://api.convoke.games/api"
    CONVOKE_API_KEY: str | None = None

    # EDHLAB
    EDHLAB_API_KEY: str | None = None
    EDHLAB_ROOT: str = "https://wmlcambifdkwygvwnpas.supabase.co"
    EDHLAB_CREATE: str = ""  # Derived from EDHLAB_ROOT in model_validator

    # EDHPlay
    EDHPLAY_API_KEY: str | None = None
    EDHPLAY_CREATE: str = "https://api.edhplay.com/api/v1/partner/rooms"

    # Playgroup Live
    PLAYGROUP_LIVE_API_URL: str = "https://playgroup.gg"
    PLAYGROUP_LIVE_API_KEY: str | None = None

    # Castlog
    CASTLOG_ENDPOINT: str = ""
    CASTLOG_SECRET: str | None = None

    # Bot configuration
    BOT_INVITE_LINK: str = (
        "https://discord.com/api/oauth2/authorize"
        "?client_id=725510263251402832"
        "&permissions=2416045137"
        "&scope=applications.commands%20bot"
    )
    INFO_EMBED_COLOR: int = 0x5A3EFD
    STARTED_EMBED_COLOR: int = 0xF8AE4A
    PENDING_EMBED_COLOR: int = 0x5A3EFD
    EMPTY_EMBED_COLOR: int = 0xCDCDCD
    ADMIN_ROLE: str = "SpellBot Admin"
    MOD_PREFIX: str = "Moderator"
    MAX_PENDING_GAMES: int = 5
    MAX_BLOCKED_USERS: int = 200
    LOCALE: str = "en"

    # Task intervals
    VOICE_GRACE_PERIOD_M: int = 10
    VOICE_AGE_LIMIT_H: int = 5
    VOICE_CLEANUP_LOOP_M: int = 30
    VOICE_CLEANUP_BATCH: int = 30
    EXPIRE_GAMES_LOOP_M: int = 10
    EXPIRE_TIME_M: int = 45
    SHARD_STATUS_UPDATE_INTERVAL_S: int = 30
    NOTIFY_GAMES_LOOP_M: int = 1
    NOTIFY_GAMES_DELAY_M: int = 5

    # DM rate limiting (self-imposed to stay well within Discord's informal
    # bot-DM ceiling; counters are kept in Redis via a sliding window).
    DM_WINDOW_SECONDS: int = 7200
    DM_WINDOW_LIMIT: int = 100
    DM_NOTIFICATION_BUDGET: int = 60
    # Notification DMs one person may get per window, so nobody can use up the whole budget.
    DM_NOTIFICATION_PER_USER: int = 5

    # Patreon
    PATREON_TOKEN: str | None = None
    PATREON_CAMPAIGN: str | None = None
    PATREON_SYNC_LOOP_M: int = 60
    PUBLIC_STATS_LOOP_M: int = 1

    # Girudo
    GIRUDO_BASE_URL: str = "https://game.girudo.com"
    GIRUDO_AUTH_URL: str = "https://game.girudo.com/auth-service/api/v1/login"
    GIRUDO_CREATE_URL: str = "https://game.girudo.com/game-service/v1/game/multiplayer"
    GIRUDO_EMAILS: str | None = None
    GIRUDO_PASSWORDS: str | None = None
    GIRUDO_DEFAULT_FORMAT_UUID: str | None = None
    GIRUDO_DEFAULT_FORMAT_NAME: str = "Commander / EDH"
    GIRUDO_DEFAULT_TCG_UUID: str | None = None
    GIRUDO_DEFAULT_TCG_NAME: str = "Magic The Gathering"
    GIRUDO_STORE_DATA_URL: str = "https://game.girudo.com/user-service/api/v1/store-data"
    GIRUDO_RETRY_ATTEMPTS: int = 2
    GIRUDO_TIMEOUT_S: int = 10
    GIRUDO_DEFAULT_TCG_MAGIC_UUID: str | None = None

    # Not from environment - set during validation
    _database_url_resolved: str | None = None

    @model_validator(mode="after")
    def resolve_derived_urls(self) -> Settings:
        """Build derived URLs from base URLs."""
        # Resolve database URL with proper driver prefix
        url = self.DATABASE_URL or f"postgresql://postgres@{self.HOST}:5432/postgres"

        # Always use a separate test database when running in pytest
        if running_in_pytest() and not url.endswith("-test"):
            url += "-test"

        object.__setattr__(self, "_database_url_resolved", psycopg_url(url))

        # Derive EDHLAB_CREATE if not explicitly set
        if not self.EDHLAB_CREATE:
            object.__setattr__(
                self,
                "EDHLAB_CREATE",
                f"{self.EDHLAB_ROOT}/functions/v1/create-spellbot-game",
            )

        return self

    @computed_field
    @property
    def RESOLVED_DATABASE_URL(self) -> str:
        """The database URL with proper driver prefix applied."""
        return self._database_url_resolved or ""

    def workaround_over_eager_caching(self, url: str) -> str:
        return f"{url}?{datetime.now(tz=UTC).date().strftime('%Y-%m-%d')}"

    @property
    def ICO_URL(self) -> str:
        return self.workaround_over_eager_caching(
            f"{self.CONTENT_ROOT}/spellbot/main/spellbot-sm.png",
        )

    @property
    def THUMB_URL(self) -> str:
        return self.workaround_over_eager_caching(f"{self.CONTENT_ROOT}/spellbot/main/spellbot.png")

    def thumb(self, guild_xid: int | None) -> str:
        """Get the thumbnail URL for a guild based on date and guild-specific branding."""
        return self.workaround_over_eager_caching(get_thumb_url(guild_xid))

    @property
    def GUILD_OBJECT(self) -> Snowflake | None:
        return Object(id=self.DEBUG_GUILD) if self.DEBUG_GUILD else None

    def require(self, *names: str) -> None:
        """
        Exit with a clear error when any of the named settings is unset.

        Called when the bot or web server starts rather than when `Settings` is built,
        so commands like `spellbot --help` and `spellbot --version` work without them.
        """
        if missing := [name for name in names if not getattr(self, name)]:
            msg = f"missing required settings: {', '.join(missing)}"
            raise SystemExit(msg)


settings = Settings()
