# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
from contextlib import aclosing
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from spellbot import database
from spellbot.database import (
    DatabaseSession,
    ProcessGlobal,
    end_session,
    stream_rows,
    to_async_url,
)

if TYPE_CHECKING:
    from decoy import Decoy


@pytest.mark.asyncio
async def test_end_session_closes_when_commit_fails(decoy: Decoy) -> None:
    """
    A failed commit must still return the connection to the pool.

    An `AsyncSession` cannot be reclaimed by the garbage collector, so skipping
    `close()` here would permanently burn a pool slot for the life of the process.
    """
    session = decoy.mock(cls=AsyncSession)
    decoy.when(await session.commit()).then_raise(RuntimeError("commit failed"))
    token = DatabaseSession.set(session)

    with pytest.raises(RuntimeError, match="commit failed"):
        await end_session(token)

    decoy.verify(await session.close(), times=1)


NUMBERS_SQL = "SELECT n FROM generate_series(1, :last) AS n ORDER BY n;"


async def open_cursors() -> int | None:
    return (await DatabaseSession.execute(text("SELECT COUNT(*) FROM pg_cursors"))).scalar()


@pytest.mark.asyncio
@pytest.mark.use_db
class TestStreamRows:
    # Batches of two: no rows, part of a batch, exactly full batches, and a leftover row.
    @pytest.mark.parametrize("last", [0, 1, 4, 5])
    async def test_yields_every_row_in_order(
        self,
        monkeypatch: pytest.MonkeyPatch,
        last: int,
    ) -> None:
        monkeypatch.setattr(database, "STREAM_BATCH_SIZE", 2)
        rows = [row[0] async for row in stream_rows(NUMBERS_SQL, {"last": last})]
        assert rows == list(range(1, last + 1))
        assert await open_cursors() == 0

    async def test_other_tasks_run_between_batches(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(database, "STREAM_BATCH_SIZE", 1)
        ticks = 0

        async def tick() -> None:
            nonlocal ticks
            while True:
                ticks += 1
                await asyncio.sleep(0)

        ticker = asyncio.create_task(tick())
        seen = [ticks async for _ in stream_rows(NUMBERS_SQL, {"last": 5})]
        ticker.cancel()
        assert len(set(seen)) == 5

    async def test_stopping_early_closes_the_cursor(self) -> None:
        async with aclosing(stream_rows(NUMBERS_SQL, {"last": 5})) as rows:
            assert (await anext(rows))[0] == 1
        assert await open_cursors() == 0

    async def test_resets_the_planner_setting(self) -> None:
        show = text("SHOW cursor_tuple_fraction")
        before = (await DatabaseSession.execute(show)).scalar()
        async with aclosing(stream_rows(NUMBERS_SQL, {"last": 5})) as rows:
            await anext(rows)
            assert (await DatabaseSession.execute(show)).scalar() == before


class TestProcessGlobal:
    def test_get_before_set(self) -> None:
        holder = ProcessGlobal[int]("widget")
        assert holder.value is None
        with pytest.raises(RuntimeError, match="database widget isn't set up"):
            holder.get()

    def test_set_and_get(self) -> None:
        holder = ProcessGlobal[int]("widget")
        holder.set(7)
        assert holder.get() == 7
        assert holder.value == 7


class TestToAsyncUrl:
    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            pytest.param("postgresql+psycopg://h/db", "postgresql+psycopg://h/db", id="psycopg"),
            pytest.param("postgresql://h/db", "postgresql+psycopg://h/db", id="plain"),
            pytest.param("sqlite:///db", "sqlite:///db", id="other"),
        ],
    )
    def test_to_async_url(self, url: str, expected: str) -> None:
        assert to_async_url(url) == expected
