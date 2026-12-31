# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import contextvars
import itertools
import logging
from dataclasses import dataclass
from functools import partial
from types import CoroutineType, ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal, cast, overload

import discord
import freezegun
import pytest
import pytest_asyncio
from click.testing import CliRunner
from decoy import matchers
from discord.ext import commands
from hupper.interfaces import IReloaderProxy
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

# Importing registers the audit.activity / audit.transaction tables on Base.metadata so they are
# created and truncated alongside the other tables in the test database.
from spellbot import (
    audit,  # noqa: F401
    operations,
)
from spellbot import cli as cli_module
from spellbot import client as client_module
from spellbot import web as web_module
from spellbot.client import build_bot
from spellbot.database import (
    DatabaseSession,
    delete_test_database,
    initialize_connection,
    new_session,
)
from spellbot.database import engine as async_engine
from spellbot.models import Base, Queue
from spellbot.models import User as UserModel
from spellbot.services.guilds import guild_cache
from spellbot.settings import Settings
from spellbot.settings import settings as runtime_settings
from spellbot.web import build_web_app
from spellbot.web.api.dashboard import panel_cache
from tests.factories import (
    AlertFactory,
    BlockFactory,
    ChannelFactory,
    GameFactory,
    GuildAwardFactory,
    GuildFactory,
    GuildMemberFactory,
    PlayFactory,
    PostFactory,
    QueueFactory,
    TokenFactory,
    UserAwardFactory,
    UserFactory,
)
from tests.factories.session import FactorySession
from tests.mocks import decoys

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Generator

    from aiohttp import web
    from aiohttp.test_utils import TestClient
    from decoy import Decoy
    from discord.app_commands import Command
    from freezegun.api import FrozenDateTimeFactory, StepTickTimeFactory, TickingDateTimeFactory

    FreezeTimeFactory = FrozenDateTimeFactory | StepTickTimeFactory | TickingDateTimeFactory

    from spellbot import SpellBot
    from spellbot.models import Channel, Game, Guild, User

logger = logging.getLogger(__name__)

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
)

# Counters for generating unique offsets in fixtures when running tests in parallel.
# Each worker gets its own counter, and offsets are calculated to avoid collisions
# across workers. Worker gw0 gets offsets 1, 2, 3...; gw1 gets 10001, 10002...; etc.
_fixture_offset_counters: dict[str, itertools.count[int]] = {}
_WORKER_OFFSET_MULTIPLIER = 10000


@overload
async def get_last_send_message(
    decoy: Decoy,
    interaction: discord.Interaction,
    kwarg: Literal["embed"],
) -> dict[str, Any]: ...


@overload
async def get_last_send_message(
    decoy: Decoy,
    interaction: discord.Interaction,
    kwarg: Literal["view"],
) -> list[dict[str, Any]]: ...


@overload
async def get_last_send_message(
    decoy: Decoy,
    interaction: discord.Interaction,
    kwarg: str,
) -> Any: ...


async def get_last_send_message(
    decoy: Decoy,
    interaction: discord.Interaction,
    kwarg: str,
) -> dict[str, Any] | list[dict[str, Any]] | Any:
    """Get `kwarg` from the latest `send_message` call on an interaction's (decoy) response."""
    captor = matchers.ValueCaptor[Any]()
    decoy.verify(
        await interaction.response.send_message(**{kwarg: captor.matcher}),
        ignore_extra_args=True,
    )
    actual = captor.value
    if kwarg == "embed":  # pragma: no cover
        assert isinstance(actual, discord.Embed)
        return actual.to_dict()
    if kwarg == "view":  # pragma: no cover
        assert isinstance(actual, discord.ui.View)
        return actual.to_components()
    return actual


async def run_command[CogT: commands.Cog, **CogCallbackP](
    command: Command[CogT, CogCallbackP, None],
    interaction: discord.Interaction,
    **kwargs: Any,
) -> None:
    """Run a discord.py app command with the given interaction and kwargs."""
    kwargs["interaction"] = interaction
    callback = cast("Callable[..., Awaitable[None]]", command.callback)
    if command.binding:  # pragma: no cover
        callback = partial(callback, command.binding)
    return await callback(**kwargs)


class Factories:
    alert = AlertFactory
    block = BlockFactory
    channel = ChannelFactory
    game = GameFactory
    guild = GuildFactory
    guild_award = GuildAwardFactory
    guild_member = GuildMemberFactory
    play = PlayFactory
    post = PostFactory
    queue = QueueFactory
    user = UserFactory
    user_award = UserAwardFactory
    token = TokenFactory


@pytest_asyncio.fixture()
async def factories() -> Factories:
    return Factories()


@pytest_asyncio.fixture
async def session_context(
    request: pytest.FixtureRequest,
    worker_id: str,
) -> contextvars.Context:
    event_loop = asyncio.get_event_loop()

    if "use_db" in request.keywords:  # pragma: no cover
        if async_engine.value is not None:
            await async_engine.value.dispose()
        await initialize_connection("spellbot-test", worker_id=worker_id)

        test_session = new_session()
        DatabaseSession.set(test_session)

        sync_db_url = Settings().RESOLVED_DATABASE_URL + f"-{worker_id}"
        sync_engine = create_engine(sync_db_url, isolation_level="AUTOCOMMIT")
        sync_session_factory = sessionmaker(bind=sync_engine, expire_on_commit=False)
        sync_session = sync_session_factory()

        def truncate_all() -> None:
            # Schema-qualify so the audit-schema tables (audit.activity / audit.transaction) are
            # reset between tests too, not just public tables.
            tables = ",".join(
                f'"{t.schema}"."{t.name}"' if t.schema else f'"{t.name}"'
                for t in reversed(Base.metadata.sorted_tables)
            )
            with sync_engine.connect() as conn:
                conn.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))

        truncate_all()

        FactorySession.current = sync_session

        def cleanup_session() -> None:
            async def finalizer() -> None:
                try:
                    sync_session.close()
                    await test_session.close()
                    truncate_all()
                    sync_engine.dispose()
                    if async_engine.value is not None:
                        await async_engine.value.dispose()
                except Exception:  # pragma: no cover
                    logger.exception("Error cleaning up test session")

            event_loop.run_until_complete(finalizer())

        request.addfinalizer(cleanup_session)

    context = contextvars.copy_context()

    def cleanup_context() -> None:
        nonlocal context
        for c in context:
            c.set(context[c])

    request.addfinalizer(cleanup_context)

    return context


@pytest.fixture(scope="session", autouse=True)
def cleanup_databases(
    request: pytest.FixtureRequest,
    worker_id: str,
) -> Generator[None]:
    yield
    if "use_db" in request.keywords:  # pragma: no cover
        delete_test_database(worker_id)


@pytest_asyncio.fixture(autouse=True)
async def use_session_context(
    request: pytest.FixtureRequest,
    session_context: contextvars.Context,
) -> None:
    if "use_db" in request.keywords:  # pragma: no cover
        for cvar in session_context:
            cvar.set(session_context[cvar])


@pytest_asyncio.fixture
async def bot() -> SpellBot:
    # In tests we create the connection using fixtures.
    return build_bot(mock_games=True, create_connection=False)


@pytest.fixture
def client(
    aiohttp_client: Callable[..., Awaitable[TestClient[web.Request, web.Application]]],
) -> TestClient[web.Request, web.Application]:
    # `setup_admin_sessions` reads `API_BASE_URL` once at construction to decide
    # whether session cookies should be `Secure`. The TestClient binds to
    # `http://127.0.0.1`, so a `Secure` cookie would be dropped on the loopback
    # round-trip and `/admin/login` -> `/admin/oauth/callback` would lose its
    # `oauth_state`. Force an `http://` base URL while the app is built.
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(runtime_settings, "API_BASE_URL", "http://127.0.0.1")
        app = build_web_app()
    event_loop = asyncio.get_event_loop()
    # Disable the test server's access logger: on Python 3.14 aiohttp's access-log
    # time formatter raises (`tm_gmtoff` is None), spamming errors during tests.
    # Browse as a real browser: aiohttp's default `User-Agent` is detected as a
    # crawler, which endpoints like the CSV exports reject. Exports also have to be
    # requested from our own pages, which browsers report in `Sec-Fetch-Site`.
    return event_loop.run_until_complete(
        aiohttp_client(
            app,
            server_kwargs={"access_log": None},
            headers={"User-Agent": BROWSER_USER_AGENT, "Sec-Fetch-Site": "same-origin"},
        ),
    )


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def guild(factories: Factories, interaction: discord.Interaction) -> Guild:
    """Create a database Guild that matches the interaction's guild."""
    assert interaction.guild is not None
    return factories.guild.create(xid=interaction.guild_id, name=interaction.guild.name)


@pytest.fixture
def add_channel(factories: Factories, guild: Guild) -> Callable[..., Channel]:
    """Add a channel to the given guild."""
    return partial(factories.channel.create, guild=guild)


@pytest.fixture
def channel(interaction: discord.Interaction, add_channel: Callable[..., Channel]) -> Channel:
    """Create a database Channel that matches the interaction's channel."""
    assert interaction.channel is not None
    assert not isinstance(interaction.channel, discord.DMChannel)
    channel_name = interaction.channel.name
    return add_channel(xid=interaction.channel_id, name=channel_name)


@pytest.fixture
def add_user(factories: Factories) -> Callable[..., User]:
    """Add a user."""
    return factories.user.create


@pytest_asyncio.fixture
async def user(interaction: discord.Interaction, add_user: Callable[..., User]) -> User:
    """Get or create a database User that matches the interaction's user."""
    result = await DatabaseSession.execute(
        select(UserModel).where(UserModel.xid == interaction.user.id),
    )
    existing = result.scalars().first()
    if existing:
        return existing
    return add_user(xid=interaction.user.id)


@pytest.fixture
def message(
    decoy: Decoy,
    decoy_guild: discord.Guild,
    decoy_channel: discord.TextChannel,
    decoy_member: discord.Member,
) -> discord.Message:
    """Create a message in the interaction's channel."""
    return decoys.message(decoy, decoy_guild, decoy_channel, decoy_member)


@pytest.fixture
def original_message(decoy: Decoy, message: discord.Message) -> discord.InteractionMessage:
    """Create `message` as an interaction's original response, which is the same message."""
    original = decoy.mock(cls=discord.InteractionMessage)
    original.id = message.id
    original.guild = message.guild
    original.channel = message.channel
    original.author = message.author
    return original


@pytest.fixture
def game(
    factories: Factories,
    guild: Guild,
    channel: Channel,
    message: discord.Message,
) -> Game:
    """Create a database Game with a post."""
    game = factories.game.create(guild=guild, channel=channel)
    factories.post.create(guild=guild, channel=channel, game=game, message_xid=message.id)
    return game


@pytest_asyncio.fixture
async def player(user: User, game: Game) -> User:
    """Put user into a game queue."""
    DatabaseSession.add(Queue(user_xid=user.xid, game_id=game.id, og_guild_xid=game.guild_xid))
    await DatabaseSession.commit()
    return user


@pytest.fixture
def unique_offset(worker_id: str) -> int:
    """
    Generate a unique offset for each test to avoid primary key conflicts in parallel tests.

    Each worker gets its own range of offsets to avoid collisions:
    - master/gw0: 1, 2, 3, ...
    - gw1: 10001, 10002, 10003, ...
    - gw2: 20001, 20002, 20003, ...
    """
    if worker_id not in _fixture_offset_counters:
        # Extract worker number from worker_id (e.g., "gw1" -> 1, "master" -> 0)
        worker_num = 0 if worker_id == "master" else int(worker_id.replace("gw", ""))
        start = worker_num * _WORKER_OFFSET_MULTIPLIER + 1
        _fixture_offset_counters[worker_id] = itertools.count(start)
    return next(_fixture_offset_counters[worker_id])


@pytest_asyncio.fixture
async def interaction(
    decoy: Decoy,
    decoy_guild: discord.Guild,
    decoy_channel: discord.TextChannel,
    decoy_member: discord.Member,
) -> discord.Interaction:
    return await decoys.interaction(decoy, decoy_guild, decoy_channel, decoy_member)


@pytest.fixture
def decoy_guild(decoy: Decoy, unique_offset: int) -> discord.Guild:
    return decoys.guild(decoy, offset=unique_offset)


@pytest.fixture
def decoy_channel(
    decoy: Decoy,
    decoy_guild: discord.Guild,
    unique_offset: int,
) -> discord.TextChannel:
    return decoys.channel(decoy, decoy_guild, offset=unique_offset)


@pytest.fixture
def decoy_member(decoy: Decoy, unique_offset: int) -> discord.Member:
    return decoys.member(decoy, offset=unique_offset)


@pytest.fixture
def decoy_message(
    decoy: Decoy,
    decoy_guild: discord.Guild,
    decoy_channel: discord.TextChannel,
    decoy_member: discord.Member,
) -> discord.Message:
    return decoys.message(decoy, decoy_guild, decoy_channel, decoy_member)


@pytest.fixture
def decoy_context(decoy: Decoy, decoy_message: discord.Message) -> commands.Context[SpellBot]:
    context = decoy.mock(cls=commands.Context)
    context.message = decoy_message
    return context


@dataclass(frozen=True)
class CliFakes:
    """What `spellbot.cli.main` calls out to, faked by the `cli` fixture."""

    configure_logging: Callable[..., None]
    build_bot: Callable[..., SpellBot]
    launch_dev_server: Callable[[bool, int], None]
    start_reloader: Callable[..., IReloaderProxy]
    reloader: IReloaderProxy
    # The coroutines handed to `uvloop.run()`, by name; each is closed rather than run.
    ran: list[str]


@pytest.fixture
def cli(decoy: Decoy, stub: Stub, monkeypatch: pytest.MonkeyPatch) -> CliFakes:
    ran: list[str] = []

    def run(coro: CoroutineType[Any, Any, None]) -> None:
        ran.append(coro.__name__)
        coro.close()

    monkeypatch.setattr(cli_module, "uvloop", SimpleNamespace(run=run))
    monkeypatch.setattr(runtime_settings, "BOT_TOKEN", "facedeadbeef")
    monkeypatch.setattr(runtime_settings, "SECRET_TOKEN", "secret")
    monkeypatch.setattr(runtime_settings, "PORT", 404)
    monkeypatch.setattr(runtime_settings, "LOG_LEVEL", "INFO")
    monkeypatch.setattr(runtime_settings, "DISABLE_UVLOOP", False)
    stub(cli_module, "configure_tracing")
    return CliFakes(
        configure_logging=stub(cli_module, "configure_logging"),
        build_bot=stub(client_module, "build_bot"),
        launch_dev_server=stub(web_module, "launch_dev_server"),
        start_reloader=stub(cli_module.hupper, "start_reloader"),
        reloader=decoy.mock(cls=IReloaderProxy),
        ran=ran,
    )


type Stub = Callable[[object, str], Any]


@pytest.fixture
def stub(
    decoy: Decoy,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Stub:
    """
    Replace `target.name` with a decoy mock of it for the test, and return the mock.

    The mock is built from the real function, so it keeps that signature. Set what it returns
    with `decoy.when(...)` and check calls with `decoy.verify(...)`.
    """
    fakes: dict[tuple[int, str], Any] = {}

    def replace(target: object, name: str) -> Any:
        # Stubbing the same target twice (say, a helper and then the test) returns the same
        # fake, so a later `decoy.when` overrides an earlier one instead of wrapping it.
        key = (id(target), name)
        if key not in fakes:
            fakes[key] = decoy.mock(func=getattr(target, name))
            if isinstance(target, type | ModuleType) or name in getattr(target, "__dict__", {}):
                monkeypatch.setattr(target, name, fakes[key])
            else:
                # The attribute comes from the object's class, or (for a proxy such as
                # `DatabaseSession`) from whatever it wraps right now. Monkeypatch would "restore"
                # it by setting the value it saw, pinning that onto the object for good, so delete
                # the override instead.
                setattr(target, name, fakes[key])
                request.addfinalizer(lambda: delattr(target, name))
        return fakes[key]

    return replace


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def freezer(request: pytest.FixtureRequest) -> Generator[FreezeTimeFactory]:
    """
    Override pytest-freezer's freezer fixture to use real_asyncio=True.

    This prevents asyncio.sleep() from hanging when time is frozen.
    See https://github.com/spulec/freezegun/issues/383
    """
    marker = request.node.get_closest_marker("freeze_time")
    args = getattr(marker, "args", ())
    kwargs = getattr(marker, "kwargs", {})
    # Enable real_asyncio to prevent asyncio.sleep() from hanging
    kwargs.setdefault("real_asyncio", True)
    with freezegun.freeze_time(*args, **kwargs) as frozen_datetime_factory:
        yield frozen_datetime_factory


@pytest_asyncio.fixture(autouse=True)
async def use_consistent_date(freezer: FreezeTimeFactory) -> None:
    freezer.move_to("1982-04-24")


@pytest.fixture(autouse=True)
def disable_integrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Clear integration credentials that `Settings` may have loaded from a local `.env`.

    Otherwise tests make real requests to third-party services on developer machines
    while silently skipping them in CI. Tests that exercise an integration patch the
    credentials they need themselves.
    """
    monkeypatch.setattr(runtime_settings, "CASTLOG_ENDPOINT", "")
    for name in (
        "CASTLOG_SECRET",
        "CONVOKE_API_KEY",
        "EDHLAB_API_KEY",
        "EDHPLAY_API_KEY",
        "PLAYGROUP_LIVE_API_KEY",
    ):
        monkeypatch.setattr(runtime_settings, name, None)


@pytest.fixture(autouse=True)
def clear_guild_cache() -> None:
    guild_cache.clear()


@pytest.fixture(autouse=True)
def clear_panel_cache() -> None:
    panel_cache.clear()


@pytest.fixture(autouse=True)
def allow_all_dms(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if "no_dm_limiter_patch" not in request.keywords:
        monkeypatch.setattr(operations, "try_consume_dm_slot", decoys.async_returning(True))
