# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from contextvars import ContextVar, Token
from typing import TYPE_CHECKING, Any, NoReturn
from uuid import uuid4

from sqlalchemy import any_, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .models import create_all, reverse_all
from .settings import settings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping, Sequence

    from sqlalchemy import Row
    from sqlalchemy.orm import QueryableAttribute
    from sqlalchemy.sql.elements import ColumnElement


logger = logging.getLogger(__name__)

context_vars: dict[ContextLocal[Any], ContextVar[Any]] = {}


class ContextLocal[ProxiedObject]:
    def __init__(self) -> None:
        context_vars[self] = ContextVar(str(uuid4()))

    @classmethod
    def of_type(cls, _: type[ProxiedObject]) -> ContextLocal[ProxiedObject]:
        return cls()

    def set(self, obj: ProxiedObject) -> Token[ProxiedObject]:
        return context_vars[self].set(obj)

    def reset(self, token: Token[ProxiedObject]) -> None:
        context_vars[self].reset(token)

    def is_set(self) -> bool:
        return context_vars[self].get(None) is not None

    def __getattr__(self, name: str) -> Any:
        obj = context_vars[self].get()
        return getattr(obj, name)

    def __copy__(self) -> NoReturn:
        raise NotImplementedError

    def __deepcopy__(self, _: Any) -> NoReturn:
        raise NotImplementedError


class ProcessGlobal[T]:
    """
    One object for the whole process, such as the engine, set by `initialize_connection`.

    `get()` fails with a clear message when nothing has been set yet, instead of an
    `AttributeError` on `None` somewhere far from the cause.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.value: T | None = None

    def set(self, obj: T) -> None:
        self.value = obj

    def get(self) -> T:
        if self.value is None:
            msg = f"database {self.name} isn't set up; call initialize_connection() first"
            raise RuntimeError(msg)
        return self.value


engine = ProcessGlobal[AsyncEngine]("engine")
connection = ProcessGlobal[AsyncConnection]("connection")
db_session_maker = ProcessGlobal[async_sessionmaker[AsyncSession]]("session maker")
DatabaseSession = ContextLocal[AsyncSession].of_type(AsyncSession)


def to_async_url(db_url: str) -> str:
    if db_url.startswith("postgresql+psycopg://"):
        return db_url
    if db_url.startswith("postgresql://"):
        return db_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return db_url


async def initialize_connection(
    app: str,
    *,
    use_transaction: bool = False,
    run_migrations: bool = True,
    worker_id: str | None = None,
) -> None:
    """
    Connect to the database.

    SpellBot follows a "scoped session per request" model typical of web
    applications, except the "request" is a bot interaction (or web request)
    and scoping is done via a `ContextVar` rather than a thread local so the
    active session propagates correctly across `await` boundaries without
    bleeding between concurrent tasks. A single `AsyncEngine` is created here
    for the lifetime of the process; each interaction then checks out its own
    `AsyncSession` from the shared `async_sessionmaker` via `begin_session()`
    / `end_session()`. By default the engine runs with `AUTOCOMMIT` isolation
    and transactions are opened explicitly per session.

    See the SQLAlchemy asyncio extension docs for background on the
    `AsyncEngine` / `AsyncSession` patterns:
    https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html

    If `use_transaction` is set to `True`, a long-lived connection is opened
    and an outer transaction is begun on it; the sessionmaker is bound to
    that connection with `join_transaction_mode="create_savepoint"` so each
    session nests inside the outer transaction via savepoints. The whole
    outer transaction can then be discarded via `rollback_transaction()`,
    which is useful for tests that want full isolation.
    """
    db_url = settings.RESOLVED_DATABASE_URL
    if worker_id:
        db_url += f"-{worker_id}"
        app += f"-{worker_id}"
    if run_migrations:  # pragma: no cover
        create_all(db_url)

    async_url = to_async_url(db_url)
    engine_obj: AsyncEngine = create_async_engine(
        async_url,
        echo=settings.DATABASE_ECHO,
        connect_args={"application_name": app},
        isolation_level=None if use_transaction else "AUTOCOMMIT",
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_POOL_MAX_OVERFLOW,
        pool_recycle=settings.DATABASE_POOL_RECYCLE_S,
        pool_pre_ping=True,
        # `QueuePool` has no idle-shrink of its own: it never drops below its
        # high-water mark. Under the default FIFO it rotates evenly through every
        # pooled connection, so all of them stay warm and none is ever left idle
        # long enough for the server to reap it. LIFO reuses the hottest connections
        # instead and lets the tail go genuinely idle, which is what allows a
        # server-side idle timeout (`idle_session_timeout`) to close them and shrink
        # the pool during quiet periods. `pool_pre_ping` above handles the resulting
        # stale connections. Without a server-side timeout LIFO alone does not lower
        # the count -- correct `DATABASE_POOL_SIZE` sizing is what bounds it.
        pool_use_lifo=True,
    )

    if use_transaction:  # pragma: no cover
        connection_obj = await engine_obj.connect()
        await connection_obj.begin()
        db_session_maker_obj = async_sessionmaker(
            bind=connection_obj,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        connection.set(connection_obj)
    else:
        db_session_maker_obj = async_sessionmaker(
            bind=engine_obj,
            expire_on_commit=False,
        )

    engine.set(engine_obj)
    db_session_maker.set(db_session_maker_obj)


def new_session() -> AsyncSession:
    return db_session_maker.get()()


async def begin_session() -> Token[AsyncSession]:
    return DatabaseSession.set(new_session())


async def rollback_session() -> None:  # pragma: no cover
    await DatabaseSession.rollback()


async def end_session(token: Token[AsyncSession]) -> None:
    # `close()` must run even if `commit()` raises, otherwise the session's
    # connection is never returned to the pool. An `AsyncSession` cannot be
    # reclaimed by the garbage collector either, since returning the connection
    # requires an await, so every failed commit would permanently burn a pool
    # slot until the process restarts.
    try:
        await DatabaseSession.commit()
    finally:
        await DatabaseSession.close()
        DatabaseSession.reset(token)
        if DatabaseSession.is_set():  # pragma: no branch
            DatabaseSession.expire_all()


async def release_connection() -> None:
    """
    Commit the current session and return its connection to the pool right away.

    For work that goes on long after its last query, such as sending a large download
    to a slow client. The session stays usable: it checks out a connection again if
    queried, and `end_session` still closes it at the end.
    """
    await DatabaseSession.commit()
    await DatabaseSession.close()


@asynccontextmanager
async def db_session_manager() -> AsyncGenerator[None]:
    token = await begin_session()
    try:
        yield
    finally:
        await end_session(token)


@asynccontextmanager
async def statement_timeout(timeout_ms: int) -> AsyncGenerator[None]:
    """
    Make Postgres cancel any one statement of the current session that runs past `timeout_ms`.

    `SET LOCAL` would do nothing here, because the engine runs in autocommit mode and so has
    no transaction block for it to live in. A plain `SET` lasts as long as the connection
    does, so it is reset before the connection goes back to the pool. The session keeps the
    same connection for both statements. An error in autocommit mode does not abort the
    connection, so the reset still runs after a statement is cancelled.
    """
    await DatabaseSession.execute(text(f"SET statement_timeout = {int(timeout_ms)}"))
    try:
        yield
    finally:
        await DatabaseSession.execute(text("RESET statement_timeout"))


# How many rows `stream_rows` reads at a time.
STREAM_BATCH_SIZE = 1000


async def stream_rows(sql: str, params: Mapping[str, Any]) -> AsyncGenerator[Row[Any]]:
    """
    Run a query and yield its rows, reading them from Postgres in batches.

    A plain `execute` loads the whole result before returning, and going through a big one
    then blocks the event loop. Here other tasks get to run between batches. Close the
    generator (see `contextlib.aclosing`) if you might stop before the last row, and stream
    only one query at a time per session.

    The cursor is `WITH HOLD` because the engine runs in autocommit mode, and any other
    cursor would be gone as soon as the statement declaring it finished.
    """
    # Postgres plans a cursor to return its first rows quickly, which can make reading all
    # of them slower. This has it plan for the whole result, as for a plain query.
    await DatabaseSession.execute(text("SET cursor_tuple_fraction = 1"))
    try:
        await DatabaseSession.execute(
            text(f"DECLARE stream_rows NO SCROLL CURSOR WITH HOLD FOR {sql}"),
            params,
        )
    finally:
        await DatabaseSession.execute(text("RESET cursor_tuple_fraction"))

    fetch = text(f"FETCH FORWARD {int(STREAM_BATCH_SIZE)} FROM stream_rows")
    try:
        while rows := (await DatabaseSession.execute(fetch)).all():
            for row in rows:
                yield row
            # Waiting on the next batch usually lets other tasks run; this makes sure of it.
            await asyncio.sleep(0)
    finally:
        await DatabaseSession.execute(text("CLOSE stream_rows"))


async def rollback_transaction() -> None:  # pragma: no cover
    if connection.value is not None and not connection.value.closed:
        await connection.value.rollback()
        await connection.value.close()
    if engine.value is not None:
        await engine.value.dispose()


def delete_test_database(worker_id: str) -> None:  # pragma: no cover
    reverse_all(f"{settings.RESOLVED_DATABASE_URL}-{worker_id}")


def any_of(
    column: ColumnElement[Any] | QueryableAttribute[Any],
    values: Sequence[Any],
) -> ColumnElement[bool]:
    """
    Build a `column = ANY(:values)` predicate using a single typed array bind.

    Equivalent in semantics to `column.in_(values)` against PostgreSQL, but
    emits a single typed array bind instead of SQLAlchemy's expanding bind
    parameters. The expanding form produces `__[POSTCOMPILE_*]` tokens in
    the captured SQL that the Datadog APM SQL obfuscator cannot parse,
    causing affected query spans to be tagged `Non-parsable SQL query` and
    dropping their per-resource stats rollups.
    """
    expression = column.expression
    return expression == any_(
        bindparam(None, list(values), type_=ARRAY(expression.type), unique=True),
    )
