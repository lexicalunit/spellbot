# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy import case, distinct, extract, func, literal, or_, select, text, true
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import aliased
from sqlalchemy.pool import NullPool

from spellbot.database import DatabaseSession, any_of
from spellbot.enums import (
    COMMANDER_FORMATS,
    GAME_BRACKET_ORDER,
    GameBracket,
    GameFormat,
    GameService,
)
from spellbot.models import Block, Channel, Game, Guild, Play, Queue, User
from spellbot.services.labels import BRACKET_LABEL, FORMAT_LABEL, SERVICE_LABEL
from spellbot.services.plays import extract_ngrams, normalize_rule
from spellbot.settings import psycopg_url, settings

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy import Select
    from sqlalchemy.orm import InstrumentedAttribute
    from sqlalchemy.sql import ColumnElement

    from spellbot.services.filters import Bucket, GuildFilter, PeriodSpec


# Formats considered "bracketable" for the bracket adoption rate.
# Precons always get a fixed bracket and cEDH never gets one, so they say nothing about adoption.
BRACKETABLE_FORMATS: frozenset[int] = frozenset(
    game_format.value
    for game_format in (COMMANDER_FORMATS - {GameFormat.PRE_CONS, GameFormat.CEDH})
    | {GameFormat.PLANECHASE}
)

# Curated allowlist of cEDH guilds used by `dashboard_casual_vs_cedh`. Any
# game on one of these servers is classified as cEDH regardless of its format
# or bracket. Guilds whose name contains "cedh" (case-insensitive) are also
# treated as cEDH without needing to be listed here.
CEDH_GUILDS: frozenset[int] = frozenset(
    {
        113555415446413312,  # Competitive EDH
        1321026027337547817,  # CriticalEDH
        682734915846275184,  # Play to Win
        530219227924267008,  # PWP
        954838268275470367,  # ka0s Tournaments
        763138565231345665,  # WreckRoomCedh
        1036729704180355202,  # Training Grounds
    },
)


def game_guild_filter(
    opts: GuildFilter,
    guild_xid: InstrumentedAttribute[int] = Game.guild_xid,
) -> list[ColumnElement[bool]]:
    """Build a list of SQLAlchemy filter clauses for `guild_xid`, by default games.guild_xid."""
    if not opts.applies:
        return []
    assert opts.xid is not None
    if opts.mode == "include":
        return [guild_xid == opts.xid]
    return [guild_xid != opts.xid]


def started_game_filters(
    period: PeriodSpec,
    opts: GuildFilter,
    *extra: ColumnElement[bool],
) -> list[ColumnElement[bool]]:
    """Filter to games that started within `period`, in the guilds `opts` selects."""
    filters: list[ColumnElement[bool]] = [
        Game.started_at.isnot(None),
        *game_guild_filter(opts),
        *extra,
    ]
    if period.start_dt is not None:
        filters.append(Game.started_at >= period.start_dt)
    return filters


def expired_game_filters(period: PeriodSpec, opts: GuildFilter) -> list[ColumnElement[bool]]:
    """Filter to games that expired (never started), created within `period`."""
    filters: list[ColumnElement[bool]] = [
        Game.started_at.is_(None),
        Game.deleted_at.isnot(None),
        *game_guild_filter(opts),
    ]
    if period.start_dt is not None:
        filters.append(Game.created_at >= period.start_dt)
    return filters


async def count_rows(stmt: Select[Any]) -> int:
    """Run a query that selects a single count."""
    return int((await DatabaseSession.execute(stmt)).scalar() or 0)


async def game_and_player_counts(filters: list[ColumnElement[bool]]) -> tuple[int, int]:
    """Count the games matching `filters` and the distinct players who played in them."""
    games = await count_rows(select(func.count(Game.id)).where(*filters))
    players = await count_rows(
        select(func.count(distinct(Play.user_xid)))
        .select_from(Play)
        .join(Game, Play.game_id == Game.id)
        .where(*filters),
    )
    return games, players


def trunc_date(column: Any, bucket: str) -> Any:
    """Apply Postgres `date_trunc` to a timestamp column."""
    return func.date_trunc(bucket, column)


def iso_str(value: Any) -> str:
    """Format a date / datetime / string as an ISO date string."""
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


async def dashboard_guilds(*, top_n: int = 100) -> list[dict[str, Any]]:
    """
    Return the top `top_n` guilds (xid + name) for the filter dropdown.

    Guilds are ordered by total number of games (descending) so the most
    popular servers appear first. Guilds with no games are excluded. `xid`
    is returned as a string because Discord snowflake IDs exceed
    JavaScript's safe-integer range and would lose precision if parsed as
    JSON numbers.
    """
    top_rows = (
        await DatabaseSession.execute(
            select(Guild.xid, Guild.name, func.count(Game.id).label("total"))
            .select_from(Guild)
            .join(Game, Game.guild_xid == Guild.xid)
            .group_by(Guild.xid, Guild.name)
            .order_by(func.count(Game.id).desc())
            .limit(top_n),
        )
    ).all()
    return [{"xid": str(int(xid)), "name": (name or "")} for xid, name, _ in top_rows]


async def dashboard_summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return the headline totals shown across the top of the dashboard."""
    game_filters = started_game_filters(period, opts)
    games, players = await game_and_player_counts(game_filters)
    expired = await count_rows(
        select(func.count(Game.id)).where(*expired_game_filters(period, opts)),
    )
    total_attempted = games + expired
    fill_rate = round(100.0 * games / total_attempted, 1) if total_attempted else 0.0

    server_filters: list[ColumnElement[bool]] = []
    if period.start_dt is not None:
        server_filters.append(Guild.updated_at >= period.start_dt)
    servers = await count_rows(select(func.count(Guild.xid)).where(*server_filters))

    bracket_rows = (
        await DatabaseSession.execute(
            select(Game.bracket, func.count(Game.id)).where(*game_filters).group_by(Game.bracket),
        )
    ).all()
    bracket_counts = {int(value): int(count) for value, count in bracket_rows}
    brackets = {b.name: bracket_counts.get(b.value, 0) for b in GameBracket}

    return {
        "games": games,
        "expired": expired,
        "fill_rate": fill_rate,
        "players": players,
        "servers": servers,
        "brackets": brackets,
        "period": period.period,
        "bucket": period.bucket,
    }


async def dashboard_totals(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return all-time totals shown in the global stat cards.

    `period` is accepted to match the standard endpoint signature but is
    intentionally ignored. `games` and `players` respect the guild filter;
    `servers` is global and intentionally ignores the guild filter.
    """
    del period
    games, players = await game_and_player_counts(
        [Game.started_at.isnot(None), *game_guild_filter(opts)],
    )
    servers = await count_rows(select(func.count(Guild.xid)))
    return {"games": games, "players": players, "servers": servers}


async def game_id_bounds(start: datetime) -> tuple[int | None, int]:
    """
    Return the lowest id of a game started at or after `start`, and the highest of one before.

    Game ids only grow, so these bound which plays a query about `start` has to read: a game
    started in the period has an id of at least the first, and an earlier game has an id of
    at most the second. `plays` has no time of its own, so without them Postgres reads all
    of it. They hold whatever the guild filter, since they bound every game. The first is
    `None` when no game started in the period; the second is `0` when none started before.
    """
    floor = await DatabaseSession.scalar(select(func.min(Game.id)).where(Game.started_at >= start))
    ceiling = await DatabaseSession.scalar(select(func.max(Game.id)).where(Game.started_at < start))
    return floor, ceiling or 0


async def new_user_bucket_series(
    period: PeriodSpec,
    opts: GuildFilter,
) -> list[dict[str, Any]]:
    """
    Bucketed count of users whose first in-scope play falls in the bucket.

    A user is counted as "new" in the bucket containing the earliest
    `Game.started_at` across all their `Play` rows (within the guild
    filter). Bounded periods restrict the result to users whose first
    in-scope play is within the period.

    For a bounded period only the users who played in it are looked at, each checked for an
    earlier in-scope play, rather than finding every user's first play since the start. The
    check reads a user's plays in game id order, so it stops at once for anyone who played
    before, and `game_id_bounds` keeps both reads to the plays they can match.
    """
    if period.start_dt is None:
        return await first_play_bucket_series(period.bucket, opts)
    start = period.start_dt
    floor, ceiling = await game_id_bounds(start)
    if floor is None:
        return []
    in_period = (
        select(
            Play.user_xid.label("user_xid"),
            func.min(Game.started_at).label("first_started"),
        )
        .select_from(Play)
        .join(Game, Play.game_id == Game.id)
        .where(*started_game_filters(period, opts), Play.game_id >= floor)
        .group_by(Play.user_xid)
        .subquery()
    )
    earlier_play = aliased(Play)
    earlier_game = aliased(Game)
    played_before = (
        select(literal(1).label("hit"))
        .select_from(earlier_play)
        .join(earlier_game, earlier_play.game_id == earlier_game.id)
        .where(
            earlier_play.user_xid == in_period.c.user_xid,
            earlier_play.game_id <= ceiling,
            earlier_game.started_at < start,
            *game_guild_filter(opts, earlier_game.guild_xid),
        )
        .limit(1)
        .lateral()
    )
    bucket_col = trunc_date(in_period.c.first_started, period.bucket).label("bucket")
    rows = (
        await DatabaseSession.execute(
            select(bucket_col, func.count(in_period.c.user_xid))
            .select_from(in_period)
            .outerjoin(played_before, true())
            .where(played_before.c.hit.is_(None))
            .group_by(bucket_col)
            .order_by(bucket_col),
        )
    ).all()
    return [{"date": iso_str(row[0]), "count": int(row[1])} for row in rows]


async def first_play_bucket_series(bucket: Bucket, opts: GuildFilter) -> list[dict[str, Any]]:
    """Bucketed count of users by their first in-scope play, over all time."""
    first_play = (
        select(
            Play.user_xid.label("user_xid"),
            func.min(Game.started_at).label("first_started"),
        )
        .select_from(Play)
        .join(Game, Play.game_id == Game.id)
        .where(Game.started_at.isnot(None), *game_guild_filter(opts))
        .group_by(Play.user_xid)
        .subquery()
    )
    bucket_col = trunc_date(first_play.c.first_started, bucket).label("bucket")
    rows = (
        await DatabaseSession.execute(
            select(bucket_col, func.count(first_play.c.user_xid))
            .group_by(bucket_col)
            .order_by(bucket_col),
        )
    ).all()
    return [{"date": iso_str(row[0]), "count": int(row[1])} for row in rows]


# The bucket sizes `active_user_series` counts in. A period's display bucket is one of them.
ACTIVE_BUCKETS: tuple[Bucket, ...] = ("day", "week", "month")


async def active_user_series(
    period: PeriodSpec,
    opts: GuildFilter,
) -> dict[Bucket, list[dict[str, Any]]]:
    """
    Bucketed counts of distinct active users, by day, week and month.

    Activity is defined as having a `Play` row tied to a `Game` whose
    `started_at` falls in the bucket. `COUNT(DISTINCT user_xid)` per bucket
    gives a true per-period active-user count. Honors the guild filter.

    One `GROUPING SETS` query counts all three bucket sizes from a single read of the plays.
    """
    filters = started_game_filters(period, opts)
    if period.start_dt is not None:
        floor, _ = await game_id_bounds(period.start_dt)
        if floor is None:
            return {bucket: [] for bucket in ACTIVE_BUCKETS}
        filters.append(Play.game_id >= floor)
    activity = (
        select(
            Play.user_xid.label("user_xid"),
            *(trunc_date(Game.started_at, bucket).label(bucket) for bucket in ACTIVE_BUCKETS),
        )
        .select_from(Play)
        .join(Game, Play.game_id == Game.id)
        .where(*filters)
        .subquery()
    )
    bucket_cols = [activity.c[bucket] for bucket in ACTIVE_BUCKETS]
    rows = (
        await DatabaseSession.execute(
            select(*bucket_cols, func.count(distinct(activity.c.user_xid))).group_by(
                func.grouping_sets(*bucket_cols),
            ),
        )
    ).all()
    # Each row belongs to one grouping set: its bucket size's column is the only one set.
    series: dict[Bucket, list[dict[str, Any]]] = {bucket: [] for bucket in ACTIVE_BUCKETS}
    for *dates, count in rows:
        bucket, date = next((b, d) for b, d in zip(ACTIVE_BUCKETS, dates, strict=True) if d)
        series[bucket].append({"date": iso_str(date), "count": int(count)})
    for points in series.values():
        points.sort(key=lambda point: point["date"])
    return series


async def dashboard_users_activity(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return user activity series: new users, DAU / WAU / MAU, and DAU:MAU ratio.

    Both `new_users` and the active-user series honor the guild filter; a user
    is counted only if they have a `Play` tied to a `Game` whose `started_at`
    falls within the relevant bucket (and within the guild scope).

    `new_users` is bucketed at `period.bucket` by the user's first in-scope
    `Game.started_at`. `dau` for the chart is bucketed at `period.bucket` so
    long windows render readably. The averages used for the stickiness ratio
    are computed at fixed `day` (DAU) and `month` (MAU) bucket sizes
    regardless of the display bucket, matching the standard "average DAU /
    average MAU" definition. `wau` and `mau` series are returned at fixed
    week / month buckets so the metric cards can average them directly.
    """
    new_users = await new_user_bucket_series(period, opts)
    active = await active_user_series(period, opts)
    # The ratio needs DAU at day granularity even when the chart is bucketed weekly or monthly.
    dau_daily, mau = active["day"], active["month"]

    avg_dau = (sum(p["count"] for p in dau_daily) / len(dau_daily)) if dau_daily else 0.0
    avg_mau = (sum(p["count"] for p in mau) / len(mau)) if mau else 0.0
    dau_mau = round(100.0 * avg_dau / avg_mau, 1) if avg_mau else 0.0

    return {
        "new_users": new_users,
        "dau": active[period.bucket],
        "wau": active["week"],
        "mau": mau,
        "dau_mau": dau_mau,
    }


async def dashboard_games(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed counts of started and expired games for the period."""
    started_filters = started_game_filters(period, opts)
    started_bucket = trunc_date(Game.started_at, period.bucket).label("bucket")
    started_rows = (
        await DatabaseSession.execute(
            select(started_bucket, func.count(Game.id))
            .where(*started_filters)
            .group_by(started_bucket)
            .order_by(started_bucket),
        )
    ).all()

    # Expired games never started, so they are placed by when they were created.
    expired_filters = expired_game_filters(period, opts)
    expired_bucket = trunc_date(Game.created_at, period.bucket).label("bucket")
    expired_rows = (
        await DatabaseSession.execute(
            select(expired_bucket, func.count(Game.id))
            .where(*expired_filters)
            .group_by(expired_bucket)
            .order_by(expired_bucket),
        )
    ).all()

    return {
        "started": [{"date": iso_str(r[0]), "count": int(r[1])} for r in started_rows],
        "expired": [{"date": iso_str(r[0]), "count": int(r[1])} for r in expired_rows],
    }


async def dashboard_player_growth(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return cumulative unique-player counts bucketed at `period.bucket`.

    Each user is attributed to the bucket containing their first in-scope
    `Game.started_at`; the series accumulates new users across buckets.
    """
    new_users = await new_user_bucket_series(period, opts)
    running = 0
    series: list[dict[str, Any]] = []
    for row in new_users:
        running += int(row["count"])
        series.append({"date": row["date"], "count": running})
    return {"cumulative_players": series}


async def dashboard_casual_vs_cedh(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return bucketed counts of started games classified as Casual vs cEDH.

    A game is classified as **cEDH** when any of the following is true:

    * `Game.guild_xid` is in :data:`CEDH_GUILDS`.
    * The owning guild's name contains "cedh" (case-insensitive).
    * `Game.format` is `GameFormat.CEDH` or `GameFormat.EDH_MAX`.

    All other started games are classified as **Casual**. The dashboard's
    guild filter is honored, so selecting a single server restricts both
    series to games on that server.
    """
    is_cedh = or_(
        any_of(Game.guild_xid, list(CEDH_GUILDS)),
        func.coalesce(Guild.name, "").ilike("%cedh%"),
        Game.format == GameFormat.CEDH.value,
        Game.format == GameFormat.EDH_MAX.value,
    )
    classification = case((is_cedh, "cedh"), else_="casual").label("classification")

    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    filters = started_game_filters(period, opts)

    rows = (
        await DatabaseSession.execute(
            select(classification, bucket_col, func.count(Game.id))
            .select_from(Game)
            .outerjoin(Guild, Guild.xid == Game.guild_xid)
            .where(*filters)
            .group_by(classification, bucket_col)
            .order_by(bucket_col),
        )
    ).all()

    series: dict[str, list[dict[str, Any]]] = {"casual": [], "cedh": []}
    for kind, bucket, count in rows:
        series[kind].append({"date": iso_str(bucket), "count": int(count)})
    return series


async def dashboard_server_popularity(
    period: PeriodSpec,
    opts: GuildFilter,
    *,
    top_n: int = 20,
    totals_min: int = 10,
) -> dict[str, Any]:
    """
    Return bucketed game counts for the top `top_n` guilds by total games.

    Also returns `totals`: every guild with at least `totals_min` games under
    the same filters, sorted by count descending. The table on the dashboard
    uses this to show all qualifying servers (a superset of those in the chart).
    """
    filters = started_game_filters(period, opts, Guild.name.isnot(None))

    total_col = func.count(Game.id).label("total")
    all_rows = (
        await DatabaseSession.execute(
            select(Guild.name, total_col)
            .select_from(Game)
            .join(Guild, Guild.xid == Game.guild_xid)
            .where(*filters)
            .group_by(Guild.name)
            .order_by(total_col.desc(), Guild.name),
        )
    ).all()
    totals = [{"name": r[0], "count": int(r[1])} for r in all_rows if int(r[1]) >= totals_min]

    top_names = [r[0] for r in all_rows[:top_n]]
    if not top_names:
        return {"series": [], "totals": totals}

    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    series_rows = (
        await DatabaseSession.execute(
            select(Guild.name, bucket_col, func.count(Game.id))
            .select_from(Game)
            .join(Guild, Guild.xid == Game.guild_xid)
            .where(*filters, any_of(Guild.name, top_names))
            .group_by(Guild.name, bucket_col)
            .order_by(bucket_col),
        )
    ).all()

    by_name: dict[str, list[dict[str, Any]]] = {name: [] for name in top_names}
    for name, bucket, count in series_rows:
        by_name[name].append({"date": iso_str(bucket), "count": int(count)})

    return {
        "series": [{"name": name, "points": by_name[name]} for name in top_names],
        "totals": totals,
    }


async def dashboard_service_popularity(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed game counts grouped by game service."""
    filters = started_game_filters(period, opts)

    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    rows = (
        await DatabaseSession.execute(
            select(SERVICE_LABEL, bucket_col, func.count(Game.id))
            .where(*filters)
            .group_by(SERVICE_LABEL, bucket_col)
            .order_by(bucket_col),
        )
    ).all()

    by_service: dict[str, list[dict[str, Any]]] = {}
    for service, bucket, count in rows:
        by_service.setdefault(service, []).append({"date": iso_str(bucket), "count": int(count)})
    series: list[dict[str, Any]] = [
        {"name": name, "points": pts} for name, pts in by_service.items()
    ]
    series.sort(key=lambda s: sum(p["count"] for p in s["points"]), reverse=True)
    return {"series": series}


async def dashboard_user_languages(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return distinct active-user counts grouped by user locale, descending."""
    filters = started_game_filters(period, opts)
    count_col = func.count(distinct(User.xid))
    rows = (
        await DatabaseSession.execute(
            select(User.locale, count_col)
            .select_from(Play)
            .join(Game, Play.game_id == Game.id)
            .join(User, Play.user_xid == User.xid)
            .where(*filters)
            .group_by(User.locale)
            .order_by(count_col.desc(), User.locale),
        )
    ).all()
    return {"rows": [{"locale": row[0], "count": int(row[1])} for row in rows]}


async def dashboard_game_languages(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return counts of started games grouped by game locale, descending."""
    filters = started_game_filters(period, opts)
    count_col = func.count(Game.id)
    rows = (
        await DatabaseSession.execute(
            select(Game.locale, count_col)
            .where(*filters)
            .group_by(Game.locale)
            .order_by(count_col.desc(), Game.locale),
        )
    ).all()
    return {"rows": [{"locale": row[0], "count": int(row[1])} for row in rows]}


async def top_guild_per_group(
    period: PeriodSpec,
    opts: GuildFilter,
    group_col: ColumnElement[Any] | InstrumentedAttribute[Any],
    key: str,
    label: Callable[[Any], str] = str,
    *extra: ColumnElement[bool],
) -> dict[str, Any]:
    """
    Return the most active guild for each distinct value of `group_col` among started games.

    Each row is keyed by `key` (the group value rendered by `label`) and carries the top guild,
    its game count, and its `share` (percent) of all games in that group.
    """
    filters = started_game_filters(period, opts, Guild.name.isnot(None), *extra)
    count_col = func.count(Game.id)
    rows = (
        await DatabaseSession.execute(
            select(group_col, Guild.xid, Guild.name, count_col)
            .select_from(Game)
            .join(Guild, Guild.xid == Game.guild_xid)
            .where(*filters)
            .group_by(group_col, Guild.xid, Guild.name)
            .order_by(group_col, count_col.desc(), Guild.name),
        )
    ).all()

    top_by_group: dict[Any, dict[str, Any]] = {}
    totals: Counter[Any] = Counter()
    for group, guild_xid, guild_name, count in rows:
        totals[group] += int(count)
        if group in top_by_group:
            continue
        top_by_group[group] = {
            key: label(group),
            "guild_xid": str(int(guild_xid)),
            "guild_name": guild_name,
            "count": int(count),
        }
    for group, row in top_by_group.items():
        row["share"] = round(row["count"] / totals[group] * 100.0, 1)
    ordered = sorted(top_by_group.values(), key=lambda r: (-r["count"], r[key]))
    return {"rows": ordered}


async def dashboard_top_guild_per_game_language(
    period: PeriodSpec,
    opts: GuildFilter,
) -> dict[str, Any]:
    """Return the most active guild for each distinct game locale."""
    return await top_guild_per_group(period, opts, Game.locale, "locale")


async def dashboard_top_guild_per_service(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return the most active guild for each game service."""
    return await top_guild_per_group(
        period,
        opts,
        SERVICE_LABEL,
        "service",
    )


async def dashboard_guild_languages(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return distinct active-guild counts grouped by guild locale, descending."""
    filters = started_game_filters(period, opts)
    count_col = func.count(distinct(Guild.xid))
    rows = (
        await DatabaseSession.execute(
            select(Guild.locale, count_col)
            .select_from(Game)
            .join(Guild, Guild.xid == Game.guild_xid)
            .where(*filters)
            .group_by(Guild.locale)
            .order_by(count_col.desc(), Guild.locale),
        )
    ).all()
    return {"rows": [{"locale": row[0], "count": int(row[1])} for row in rows]}


async def dashboard_hour_of_day(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return counts of started games per UTC hour of the day (0-23).

    The histogram is computed in UTC; the client shifts the bucket labels
    by the browser's timezone offset to display local hours.
    """
    filters = started_game_filters(period, opts)
    hour_col = extract("hour", Game.started_at).label("hour")
    rows = (
        await DatabaseSession.execute(
            select(hour_col, func.count(Game.id))
            .where(*filters)
            .group_by(hour_col)
            .order_by(hour_col),
        )
    ).all()
    counts = {int(h): int(c) for h, c in rows}
    return {"hours": [{"hour": h, "count": counts.get(h, 0)} for h in range(24)]}


async def dashboard_day_of_week(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return counts of started games per UTC day of the week (0=Sun..6=Sat)."""
    filters = started_game_filters(period, opts)
    dow_col = extract("dow", Game.started_at).label("dow")
    rows = (
        await DatabaseSession.execute(
            select(dow_col, func.count(Game.id))
            .where(*filters)
            .group_by(dow_col)
            .order_by(dow_col),
        )
    ).all()
    counts = {int(d): int(c) for d, c in rows}
    return {"days": [{"dow": d, "count": counts.get(d, 0)} for d in range(7)]}


async def dashboard_popular_formats(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return counts of started games grouped by format, descending."""
    filters = started_game_filters(period, opts)
    count_col = func.count(Game.id)
    rows = (
        await DatabaseSession.execute(
            select(FORMAT_LABEL, count_col)
            .where(*filters)
            .group_by(FORMAT_LABEL)
            .order_by(count_col.desc(), FORMAT_LABEL),
        )
    ).all()
    return {"rows": [{"format": row[0], "count": int(row[1])} for row in rows]}


async def dashboard_popular_seats(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return counts of started games grouped by seat count, descending."""
    filters = started_game_filters(period, opts)
    count_col = func.count(Game.id)
    rows = (
        await DatabaseSession.execute(
            select(Game.seats, count_col)
            .where(*filters)
            .group_by(Game.seats)
            .order_by(count_col.desc(), Game.seats),
        )
    ).all()
    return {"rows": [{"seats": int(row[0]), "count": int(row[1])} for row in rows]}


async def dashboard_bracket_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return bucketed bracket adoption rate (percent) among bracketable formats.

    Adoption is `count(games where bracket is set) / count(games)` restricted
    to games whose `format` is in `BRACKETABLE_FORMATS` and which have started.

    Also returns `leaders`: one row per non-`NONE` bracket with the guild that
    has the most games of that bracket under the same filters. Brackets with
    no qualifying games are included with `server=None` and `count=0`.
    """
    bracketable = Game.format.in_(BRACKETABLE_FORMATS)
    filters = started_game_filters(period, opts, bracketable)
    rows = (
        await DatabaseSession.execute(
            bucketed_adoption_rate(period, filters, Game.bracket != GameBracket.NONE.value),
        )
    ).all()

    top = await top_guild_per_group(
        period,
        opts,
        BRACKET_LABEL,
        "bracket",
        str,
        bracketable,
        Game.bracket != GameBracket.NONE.value,
    )
    by_bracket = {row["bracket"]: row for row in top["rows"]}
    leaders: list[dict[str, Any]] = []
    for bracket in GAME_BRACKET_ORDER:
        if bracket is GameBracket.NONE:
            continue
        leader = by_bracket.get(bracket.title, {})
        leaders.append(
            {
                "bracket": bracket.title,
                "server": leader.get("guild_name"),
                "count": leader.get("count", 0),
            },
        )
    return {"rate": adoption_points(rows), "leaders": leaders}


async def dashboard_avg_wait_time(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed average wait time (in minutes) between `created_at` and `started_at`."""
    filters = started_game_filters(period, opts)
    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    avg_col = func.avg(
        extract("epoch", Game.started_at) - extract("epoch", Game.created_at),
    ).label("avg_seconds")
    rows = (
        await DatabaseSession.execute(
            select(bucket_col, avg_col).where(*filters).group_by(bucket_col).order_by(bucket_col),
        )
    ).all()
    return {
        "series": [
            {"date": iso_str(r[0]), "minutes": round(float(r[1] or 0) / 60.0, 1)} for r in rows
        ],
    }


async def dashboard_top_players(
    period: PeriodSpec,
    opts: GuildFilter,
    *,
    top_n: int = 20,
) -> dict[str, Any]:
    """Return the top `top_n` players by number of started games played."""
    filters = started_game_filters(period, opts)
    count_col = func.count(Play.game_id).label("count")
    rows = (
        await DatabaseSession.execute(
            select(Play.user_xid, User.name, count_col)
            .select_from(Play)
            .join(Game, Play.game_id == Game.id)
            .join(User, User.xid == Play.user_xid)
            .where(*filters)
            .group_by(Play.user_xid, User.name)
            .order_by(count_col.desc())
            .limit(top_n),
        )
    ).all()
    return {
        "rows": [
            {"user_xid": str(int(row[0])), "name": row[1], "count": int(row[2])} for row in rows
        ],
    }


async def dashboard_top_blocked(
    period: PeriodSpec,
    opts: GuildFilter,
    *,
    top_n: int = 20,
) -> dict[str, Any]:
    """
    Return the top `top_n` blocked users globally, ordered by block count.

    Blocks are not guild-scoped and do not have a per-period meaning here,
    so both `period` and `opts` are intentionally ignored: the table
    always shows all-time totals across all servers.
    """
    del period, opts
    count_col = func.count(Block.user_xid).label("count")
    rows = (
        await DatabaseSession.execute(
            select(Block.blocked_user_xid, User.name, count_col)
            .select_from(Block)
            .join(User, User.xid == Block.blocked_user_xid)
            .group_by(Block.blocked_user_xid, User.name)
            .order_by(count_col.desc())
            .limit(top_n),
        )
    ).all()
    return {
        "rows": [
            {"user_xid": str(int(row[0])), "name": row[1], "count": int(row[2])} for row in rows
        ],
    }


async def dashboard_games_per_player(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return the games-per-player histogram with the median marked.

    Counts are bucketed 1..20 with an overflow `21+` bucket for tails.
    """
    filters = started_game_filters(period, opts)
    rows = (
        await DatabaseSession.execute(
            select(Play.user_xid, func.count(Game.id).label("count"))
            .select_from(Play)
            .join(Game, Play.game_id == Game.id)
            .where(*filters)
            .group_by(Play.user_xid),
        )
    ).all()
    counts = sorted(int(r[1]) for r in rows)
    if counts:
        mid = len(counts) // 2
        median = counts[mid] if len(counts) % 2 else (counts[mid - 1] + counts[mid]) / 2
    else:
        median = 0
    freq = Counter(counts)
    cap = 20
    max_count = max(counts) if counts else 0
    histogram = [
        {"bucket": str(i), "players": freq.get(i, 0)} for i in range(1, min(max_count, cap) + 1)
    ]
    if max_count > cap:
        overflow = sum(v for k, v in freq.items() if k > cap)
        histogram.append({"bucket": f"{cap + 1}+", "players": overflow})
    return {"median": median, "histogram": histogram}


async def dashboard_rules(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return the top game rules and bigram / trigram phrases for a word cloud."""
    filters = started_game_filters(period, opts, Game.rules.isnot(None), Game.rules != "")
    rules_rows = (await DatabaseSession.execute(select(Game.rules).where(*filters))).all()
    rules_list = [r[0] for r in rules_rows if r[0]]
    rule_counter: Counter[str] = Counter()
    ngram_counter: Counter[str] = Counter()
    for rule in rules_list:
        normalized = normalize_rule(rule)
        if not normalized:
            continue
        rule_counter[normalized] += 1
        for bigram in extract_ngrams(normalized, 2):
            ngram_counter[bigram] += 1
        for trigram in extract_ngrams(normalized, 3):
            ngram_counter[trigram] += 1
    top_rules = [{"rule": rule, "count": count} for rule, count in rule_counter.most_common(20)]
    rule_ngrams = [
        {"phrase": phrase, "count": count} for phrase, count in ngram_counter.most_common(75)
    ]
    return {"top_rules": top_rules, "rule_ngrams": rule_ngrams}


# Most periods after the cohort start shown in the retention table; retention has flattened
# out well before this, and more columns only make the table unreadably wide.
COHORT_MAX_OFFSET = 12


def cohort_offset(unit: Literal["week", "month"], cohort: datetime, played: datetime) -> int:
    """Return how many whole `unit`s after `cohort` the `played` period starts."""
    if unit == "month":
        return (played.year - cohort.year) * 12 + (played.month - cohort.month)
    return (played - cohort).days // 7


async def dashboard_cohort_retention(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return cohort retention as `cohorts[cohort].periods[offset] -> percent`.

    A user's cohort is the week containing their first in-scope `Game.started_at`, or the
    month for wide periods (bucketed by month) so the table stays a readable size. For each
    later week (or month), we report the percent of that cohort who played at least one game
    in it, for at most `COHORT_MAX_OFFSET` periods after the cohort start.

    The result includes one cohort row per distinct first-play period within the (optional)
    period bound, ordered ascending by cohort. `unit` is "week" or "month", and `max_offset`
    is the largest offset seen across all cohorts (>= 0), useful for sizing the heatmap on
    the client.
    """
    unit: Literal["week", "month"] = "month" if period.bucket == "month" else "week"
    inner_filters: list[ColumnElement[bool]] = [
        Game.started_at.isnot(None),
        *game_guild_filter(opts),
    ]
    first_play = (
        select(
            Play.user_xid.label("user_xid"),
            func.min(func.date_trunc(unit, Game.started_at)).label("cohort"),
        )
        .select_from(Play)
        .join(Game, Play.game_id == Game.id)
        .where(*inner_filters)
        .group_by(Play.user_xid)
        .subquery()
    )
    play_periods = (
        select(
            Play.user_xid.label("user_xid"),
            func.date_trunc(unit, Game.started_at).label("play_period"),
        )
        .select_from(Play)
        .join(Game, Play.game_id == Game.id)
        .where(*inner_filters)
        .distinct()
        .subquery()
    )
    outer_filters: list[ColumnElement[bool]] = []
    if period.start_dt is not None:
        outer_filters.append(first_play.c.cohort >= period.start_dt)
    rows = (
        await DatabaseSession.execute(
            select(
                first_play.c.cohort,
                play_periods.c.play_period,
                func.count(distinct(play_periods.c.user_xid)).label("returners"),
            )
            .select_from(first_play)
            .join(play_periods, first_play.c.user_xid == play_periods.c.user_xid)
            .where(*outer_filters)
            .group_by(first_play.c.cohort, play_periods.c.play_period)
            .order_by(first_play.c.cohort, play_periods.c.play_period),
        )
    ).all()

    grouped: dict[Any, dict[int, int]] = {}
    max_offset = 0
    for cohort_dt, play_period, returners in rows:
        offset = max(0, cohort_offset(unit, cohort_dt, play_period))
        if offset > COHORT_MAX_OFFSET:
            continue
        grouped.setdefault(cohort_dt, {})[offset] = int(returners)
        max_offset = max(max_offset, offset)

    cohorts: list[dict[str, Any]] = []
    for cohort_dt in sorted(grouped.keys()):
        offsets = grouped[cohort_dt]
        size = offsets[0]
        periods = [
            {"offset": off, "count": count, "pct": round(100.0 * count / size, 1)}
            for off, count in sorted(offsets.items())
        ]
        cohorts.append({"cohort": iso_str(cohort_dt), "size": size, "periods": periods})
    return {"cohorts": cohorts, "unit": unit, "max_offset": max_offset}


async def dashboard_activity_heatmap(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return started-game counts as a `day-of-week x hour-of-day` matrix.

    Counts are computed in UTC; the client shifts hours by the browser's
    timezone offset to produce a local-time heatmap. `dow` follows Postgres'
    `extract('dow', ...)` convention: 0=Sunday .. 6=Saturday.
    """
    filters = started_game_filters(period, opts)
    dow_col = extract("dow", Game.started_at).label("dow")
    hour_col = extract("hour", Game.started_at).label("hour")
    rows = (
        await DatabaseSession.execute(
            select(dow_col, hour_col, func.count(Game.id))
            .where(*filters)
            .group_by(dow_col, hour_col)
            .order_by(dow_col, hour_col),
        )
    ).all()
    return {
        "cells": [{"dow": int(r[0]), "hour": int(r[1]), "count": int(r[2])} for r in rows],
    }


async def dashboard_wait_time_distribution(
    period: PeriodSpec,
    opts: GuildFilter,
) -> dict[str, Any]:
    """
    Return bucketed wait-time percentiles (p50 / p95 / p99) in minutes.

    Wait time per game is `started_at - created_at`. Percentiles are
    computed per bucket using Postgres' `percentile_cont` aggregate.
    """
    filters = started_game_filters(period, opts)
    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    wait_seconds = extract("epoch", Game.started_at) - extract("epoch", Game.created_at)
    p50 = func.percentile_cont(0.5).within_group(wait_seconds).label("p50")
    p95 = func.percentile_cont(0.95).within_group(wait_seconds).label("p95")
    p99 = func.percentile_cont(0.99).within_group(wait_seconds).label("p99")
    rows = (
        await DatabaseSession.execute(
            select(bucket_col, p50, p95, p99)
            .where(*filters)
            .group_by(bucket_col)
            .order_by(bucket_col),
        )
    ).all()

    def to_minutes(value: Any) -> float:
        return round(float(value) / 60.0, 1)

    return {
        "p50": [{"date": iso_str(r[0]), "minutes": to_minutes(r[1])} for r in rows],
        "p95": [{"date": iso_str(r[0]), "minutes": to_minutes(r[2])} for r in rows],
        "p99": [{"date": iso_str(r[0]), "minutes": to_minutes(r[3])} for r in rows],
    }


def bucketed_adoption_rate(
    period: PeriodSpec,
    filters: list[ColumnElement[bool]],
    adopted_predicate: ColumnElement[bool],
) -> Any:
    """Build a `(bucket, adopted_pct)` query for a started-game adoption rate."""
    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    adopted = func.sum(case((adopted_predicate, 1), else_=0))
    total = func.count(Game.id)
    return (
        select(bucket_col, adopted.label("adopted"), total.label("total"))
        .where(*filters)
        .group_by(bucket_col)
        .order_by(bucket_col)
    )


def adoption_points(rows: Any) -> list[dict[str, Any]]:
    """Convert `(bucket, adopted, total)` rows into `{date, count}` percent points."""
    points: list[dict[str, Any]] = []
    for bucket, adopted, total in rows:
        rate = (float(adopted) / float(total)) * 100.0
        points.append({"date": iso_str(bucket), "count": round(rate, 2)})
    return points


async def started_game_adoption(
    period: PeriodSpec,
    opts: GuildFilter,
    adopted_predicate: ColumnElement[bool],
    *scope: ColumnElement[bool],
) -> dict[str, Any]:
    """
    Return bucketed adoption rate (percent) of started games matching `adopted_predicate`.

    The denominator is every started game in the period, narrowed by any `scope` filters for
    features that only apply to some games (e.g. Convoke-only features).
    """
    filters = started_game_filters(period, opts, *scope)
    rows = (
        await DatabaseSession.execute(bucketed_adoption_rate(period, filters, adopted_predicate))
    ).all()
    return {"rate": adoption_points(rows)}


async def dashboard_voice_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed adoption rate (percent) of started games with a voice channel."""
    return await started_game_adoption(period, opts, Game.voice_xid.isnot(None))


async def dashboard_blind_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed adoption rate (percent) of started games created as blind."""
    return await started_game_adoption(period, opts, Game.blind.is_(True))


async def dashboard_to_mode_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed adoption rate (percent) of started games created in TO mode."""
    return await started_game_adoption(period, opts, Game.to_mode.is_(True))


async def dashboard_competitive_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return bucketed adoption rate (percent) of started Convoke games created in competitive mode.

    Competitive mode only changes Convoke games, so only those are counted.
    """
    return await started_game_adoption(
        period,
        opts,
        Game.competitive_mode.is_(True),
        Game.service == GameService.CONVOKE.value,
    )


async def dashboard_playgroup_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """Return bucketed adoption rate (percent) of started games played on Playgroup Live."""
    return await started_game_adoption(
        period,
        opts,
        Game.service == GameService.PLAYGROUP_LIVE.value,
    )


async def dashboard_castlog_adoption(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return bucketed rate (percent) of started Convoke games that have a Castlog report.

    Castlog reports only arrive through Convoke's post-game metadata, so only Convoke games
    are counted. A game has a report once SpellBot stores Castlog's link in its metadata.
    """
    return await started_game_adoption(
        period,
        opts,
        func.jsonb_extract_path(Game.game_metadata, "links", "castlog").isnot(None),
        Game.service == GameService.CONVOKE.value,
    )


async def dashboard_war_usage(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return Convoke Guild War (`/war`) usage: every war game created within `period`.

    A war game opens its Convoke table as soon as it's posted, so players often go straight to
    Convoke without filling the game's seats here. Such a game only starts once Convoke reports
    its results, so games are bucketed by creation time, and those that never started are
    counted as unplayed.

    - `played` / `unplayed`: bucketed counts of war games by creation time.
    - `servers`: every server with war games, with its game, played and war counts.
    - `wars`: every war, with its game, played and server counts.
    """
    filters = [Game.war_id.isnot(None), *game_guild_filter(opts)]
    if period.start_dt is not None:
        filters.append(Game.created_at >= period.start_dt)
    games_col = func.count(Game.id)
    played_col = func.count(Game.started_at)

    server_rows = (
        await DatabaseSession.execute(
            select(
                Game.guild_xid,
                Guild.name,
                games_col,
                played_col,
                func.count(distinct(Game.war_id)),
                func.max(Game.created_at),
            )
            .select_from(Game)
            .join(Guild, Guild.xid == Game.guild_xid)
            .where(*filters)
            .group_by(Game.guild_xid, Guild.name)
            .order_by(games_col.desc(), Game.guild_xid),
        )
    ).all()
    servers = [
        {
            "guild_xid": str(int(r[0])),
            "name": r[1] or str(int(r[0])),
            "games": int(r[2]),
            "played": int(r[3]),
            "wars": int(r[4]),
            "last_game": iso_str(r[5]),
        }
        for r in server_rows
    ]

    war_rows = (
        await DatabaseSession.execute(
            select(
                Game.war_id,
                func.max(Game.war_title),
                games_col,
                played_col,
                func.count(distinct(Game.guild_xid)),
                func.min(Game.created_at),
                func.max(Game.created_at),
            )
            .where(*filters)
            .group_by(Game.war_id)
            .order_by(games_col.desc(), Game.war_id),
        )
    ).all()
    wars = [
        {
            "war_id": r[0],
            "title": r[1] or r[0],
            "games": int(r[2]),
            "played": int(r[3]),
            "servers": int(r[4]),
            "first_game": iso_str(r[5]),
            "last_game": iso_str(r[6]),
        }
        for r in war_rows
    ]

    bucket_col = trunc_date(Game.created_at, period.bucket).label("bucket")
    bucket_rows = (
        await DatabaseSession.execute(
            select(bucket_col, played_col, games_col)
            .where(*filters)
            .group_by(bucket_col)
            .order_by(bucket_col),
        )
    ).all()
    return {
        "played": [{"date": iso_str(r[0]), "count": int(r[1])} for r in bucket_rows],
        "unplayed": [{"date": iso_str(r[0]), "count": int(r[2] - r[1])} for r in bucket_rows],
        "servers": servers,
        "wars": wars,
    }


async def dashboard_mythic_verification(
    period: PeriodSpec,
    opts: GuildFilter,
) -> dict[str, Any]:
    """
    Return bucketed Mythic Track verification rate (percent) of plays.

    Restricted to plays on games whose guild has `enable_mythic_track`
    enabled; a play counts as verified when its `verified_at` is set.
    Honors the dashboard's guild filter so a single server can be inspected.
    """
    filters = started_game_filters(period, opts, Guild.enable_mythic_track.is_(True))
    bucket_col = trunc_date(Game.started_at, period.bucket).label("bucket")
    verified = func.sum(case((Play.verified_at.isnot(None), 1), else_=0))
    total = func.count(Play.game_id)
    rows = (
        await DatabaseSession.execute(
            select(bucket_col, verified.label("verified"), total.label("total"))
            .select_from(Play)
            .join(Game, Play.game_id == Game.id)
            .join(Guild, Guild.xid == Game.guild_xid)
            .where(*filters)
            .group_by(bucket_col)
            .order_by(bucket_col),
        )
    ).all()
    return {"rate": adoption_points(rows)}


async def dashboard_queue_depth(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return the current number of users waiting in pending games, by format.

    Pending = `Game.started_at IS NULL AND Game.deleted_at IS NULL`. The
    `period` argument is ignored (this is a real-time gauge); `opts` is
    honored so a single server can be inspected.
    """
    del period
    filters: list[ColumnElement[bool]] = [
        Game.started_at.is_(None),
        Game.deleted_at.is_(None),
        *game_guild_filter(opts),
    ]
    total = int(
        (
            await DatabaseSession.execute(
                select(func.count(Queue.user_xid))
                .select_from(Queue)
                .join(Game, Queue.game_id == Game.id)
                .where(*filters),
            )
        ).scalar_one(),
    )
    count_col = func.count(Queue.user_xid).label("count")
    rows = (
        await DatabaseSession.execute(
            select(FORMAT_LABEL, count_col)
            .select_from(Queue)
            .join(Game, Queue.game_id == Game.id)
            .where(*filters)
            .group_by(FORMAT_LABEL)
            .order_by(count_col.desc(), FORMAT_LABEL),
        )
    ).all()
    return {
        "total": total,
        "by_format": [{"format": row[0], "count": int(row[1])} for row in rows],
    }


async def dashboard_active_queues(period: PeriodSpec, opts: GuildFilter) -> dict[str, Any]:
    """
    Return one row per pending game that currently has at least one player queued.

    Pending = `Game.started_at IS NULL AND Game.deleted_at IS NULL`. The
    `period` argument is ignored (this is a real-time gauge); `opts` is
    honored so a single server can be inspected. Each row carries the
    Discord IDs of the guild and channel so the dashboard can deep-link to
    the channel via `https://discord.com/channels/{guild_xid}/{channel_xid}`,
    and `wait_seconds` measures how long the game has been pending using the
    server's current UTC clock. `xid` values are returned as strings because
    Discord snowflake IDs exceed JavaScript's safe-integer range.
    """
    del period
    filters: list[ColumnElement[bool]] = [
        Game.started_at.is_(None),
        Game.deleted_at.is_(None),
        *game_guild_filter(opts),
    ]
    players_col = func.count(Queue.user_xid).label("players")
    rows = (
        await DatabaseSession.execute(
            select(
                Game.guild_xid,
                Guild.name.label("guild_name"),
                Game.channel_xid,
                Channel.name.label("channel_name"),
                FORMAT_LABEL,
                BRACKET_LABEL,
                Game.created_at,
                players_col,
            )
            .select_from(Game)
            .join(Queue, Queue.game_id == Game.id)
            .join(Guild, Guild.xid == Game.guild_xid)
            .join(Channel, Channel.xid == Game.channel_xid)
            .where(*filters)
            .group_by(
                Game.id,
                Game.guild_xid,
                Guild.name,
                Game.channel_xid,
                Channel.name,
                Game.format,
                Game.bracket,
                Game.created_at,
            )
            .order_by(Game.created_at.desc(), Guild.name, Channel.name),
        )
    ).all()
    now = datetime.now(UTC)
    return {
        "rows": [
            {
                "guild_xid": str(int(row[0])),
                "guild_name": row[1] or "",
                "channel_xid": str(int(row[2])),
                "channel_name": row[3] or "",
                "format": row[4],
                "bracket": row[5],
                "wait_seconds": max(
                    0,
                    int((now - row[6].replace(tzinfo=UTC)).total_seconds()),
                ),
                "players": int(row[7]),
            }
            for row in rows
        ],
    }


# Maximum number of result rows returned by the SQL console. One extra row is
# fetched to detect (and flag) truncation without serializing the whole result.
SQL_CONSOLE_MAX_ROWS = 1000

# Statement timeout (ms) applied to the SQL console transaction so a runaway
# query cannot tie up a database connection indefinitely.
SQL_CONSOLE_TIMEOUT_MS = 15000

# Integers outside JavaScript's safe range lose precision once parsed by the
# browser, so they are serialized as strings instead (e.g. Discord snowflakes).
JS_SAFE_INT = 2**53


def json_cell(value: Any) -> Any:
    """Coerce a single result cell into a JSON-serializable value."""
    if value is None or isinstance(value, (bool, str, float)):
        return value
    if isinstance(value, int):
        return value if -JS_SAFE_INT < value < JS_SAFE_INT else str(value)
    return str(value)


# Set when the console's role can do more than read: it is a superuser, can make roles or
# databases, bypasses row security, can run server programs or touch server files, or can
# create in a schema or write to a table or sequence. A role like that could get out of the
# read-only transaction (a query can `COMMIT` and keep going) or run commands on the server.
SQL_CONSOLE_UNSAFE_ROLE = """
SELECT
    r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolbypassrls
    OR pg_has_role(current_user, 'pg_execute_server_program', 'MEMBER')
    OR pg_has_role(current_user, 'pg_read_server_files', 'MEMBER')
    OR pg_has_role(current_user, 'pg_write_server_files', 'MEMBER')
    OR EXISTS (
        SELECT 1 FROM pg_namespace n
        WHERE n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
        AND has_schema_privilege(n.oid, 'CREATE')
    )
    OR EXISTS (
        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
        AND (
            (
                c.relkind IN ('r', 'p')
                AND has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE')
            )
            OR (c.relkind = 'S' AND has_sequence_privilege(c.oid, 'UPDATE'))
        )
    )
FROM pg_roles r
WHERE r.rolname = current_user
"""


async def dashboard_run_sql(query: str) -> dict[str, Any]:
    """
    Run an ad-hoc read-only SQL query for the admin SQL console.

    The query runs as the SELECT-only role in `SQL_CONSOLE_DATABASE_URL`, on a connection
    of its own, and the console stays off until that is set. A query can end the read-only
    transaction with `COMMIT` and keep going, so the role's privileges are what keep the
    data safe. The console checks the role first and refuses one that can do more than read
    (see `SQL_CONSOLE_UNSAFE_ROLE`). The query still runs inside a `READ ONLY` transaction
    with a statement timeout that is rolled back. Results are capped at
    `SQL_CONSOLE_MAX_ROWS` rows.

    Returns `{"columns", "rows", "row_count", "truncated"}` on success, or
    `{"error": <message>}` if the console is off, its role can do more than read, the
    statement is empty, or the database rejects it.
    """
    query = query.strip().rstrip(";").strip()
    if not query:
        return {"error": "Empty query."}
    if not settings.SQL_CONSOLE_DATABASE_URL:
        return {
            "error": (
                "The SQL console is off. Set SQL_CONSOLE_DATABASE_URL to a SELECT-only"
                " database role to turn it on."
            ),
        }
    console_engine = create_async_engine(
        psycopg_url(settings.SQL_CONSOLE_DATABASE_URL),
        connect_args={"application_name": "spellbot-sql-console"},
        poolclass=NullPool,
    )
    try:
        async with console_engine.connect() as conn:
            trans = await conn.begin()
            try:
                await conn.execute(text("SET TRANSACTION READ ONLY"))
                await conn.execute(
                    text(f"SET LOCAL statement_timeout = {int(SQL_CONSOLE_TIMEOUT_MS)}"),
                )
                if (await conn.execute(text(SQL_CONSOLE_UNSAFE_ROLE))).scalar():
                    return {
                        "error": (
                            "The SQL console's database role can do more than SELECT."
                            " Point SQL_CONSOLE_DATABASE_URL at a SELECT-only role."
                        ),
                    }
                result = await conn.execute(text(query))
                if not result.returns_rows:
                    return {"columns": [], "rows": [], "row_count": 0, "truncated": False}
                columns = list(result.keys())
                fetched = result.fetchmany(SQL_CONSOLE_MAX_ROWS + 1)
                truncated = len(fetched) > SQL_CONSOLE_MAX_ROWS
                rows = [[json_cell(cell) for cell in row] for row in fetched[:SQL_CONSOLE_MAX_ROWS]]
                return {
                    "columns": columns,
                    "rows": rows,
                    "row_count": len(rows),
                    "truncated": truncated,
                }
            finally:
                # Discard the transaction (and any work it attempted).
                await trans.rollback()
    except SQLAlchemyError as ex:
        # Surface the database error text (e.g. syntax errors, read-only
        # violations) back to the console rather than 500-ing the request.
        message = str(getattr(ex, "orig", ex)) or ex.__class__.__name__
        return {"error": message.strip()}
    finally:
        await console_engine.dispose()
