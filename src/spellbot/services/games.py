# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import TYPE_CHECKING, cast

from ddtrace.trace import tracer
from sqlalchemy import TIMESTAMP, delete, func, literal, select, update
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import aliased
from sqlalchemy.sql.expression import and_, asc, column, or_
from sqlalchemy.sql.functions import count

from spellbot.data import (
    ChannelData,
    GameData,
    GuildData,
    PlayerDataDict,
    PostData,
    QueueData,
    UserData,
)
from spellbot.database import DatabaseSession, any_of
from spellbot.enums import GameBracket, GameFormat, GameService
from spellbot.models import (
    Block,
    Channel,
    Game,
    GameStatus,
    Guild,
    Play,
    Post,
    Queue,
    User,
    UserAward,
    column_length,
)
from spellbot.settings import settings

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

    from spellbot.data import ChannelModes, GameCriteria, GameLinkDetails


logger = logging.getLogger(__name__)

MAX_GAME_LINK_LEN = column_length(Game.game_link)
# A Discord ID is a snowflake: a positive integer that fits a `bigint`, sent as a digit string.
DISCORD_XID = re.compile(r"[1-9][0-9]{0,18}")
MAX_XID = 2**63 - 1


async def load_players(
    games: Sequence[Game],
) -> tuple[dict[int, list[User]], dict[int, list[Play]]]:
    """
    Load each game's players, and each game's plays, in three queries at most.

    A pending game's players are its queue; a started game's are its plays. Players keep
    the order the users table returns them in, as they always have.
    """
    game_ids = [game.id for game in games]
    plays_by_game: dict[int, list[Play]] = {game_id: [] for game_id in game_ids}
    plays = await DatabaseSession.execute(select(Play).where(any_of(Play.game_id, game_ids)))
    for play in plays.scalars():
        plays_by_game[play.game_id].append(play)

    xids_by_game = {
        game.id: {play.user_xid for play in plays_by_game[game.id]}
        for game in games
        if game.started_at is not None
    }
    if pending_ids := [game.id for game in games if game.started_at is None]:
        queues = await DatabaseSession.execute(
            select(Queue.game_id, Queue.user_xid).where(any_of(Queue.game_id, pending_ids)),
        )
        for game_id in pending_ids:
            xids_by_game[game_id] = set()
        for game_id, user_xid in queues:
            xids_by_game[game_id].add(user_xid)

    all_xids = sorted(set().union(*xids_by_game.values()))
    users = list(
        (await DatabaseSession.execute(select(User).where(any_of(User.xid, all_xids)))).scalars(),
    )
    players_by_game = {
        game_id: [user for user in users if user.xid in xids]
        for game_id, xids in xids_by_game.items()
    }
    return players_by_game, plays_by_game


async def game_players(game: Game) -> list[User]:
    """Return the game's players: its queue while pending, its plays once started."""
    return (await load_players([game]))[0][game.id]


async def games_to_data(games: Sequence[Game]) -> list[GameData]:
    """
    Build `GameData` for many games with a fixed number of queries.

    The related guilds, channels, posts, players and plays are each loaded once for the
    whole batch, rather than once per game.
    """
    if not games:
        return []
    game_ids = [game.id for game in games]
    guild_rows = await DatabaseSession.execute(
        select(Guild).where(any_of(Guild.xid, sorted({game.guild_xid for game in games}))),
    )
    guilds = {guild.xid: guild for guild in guild_rows.scalars()}
    channel_rows = await DatabaseSession.execute(
        select(Channel).where(any_of(Channel.xid, sorted({game.channel_xid for game in games}))),
    )
    channels = {channel.xid: ChannelData.from_model(channel) for channel in channel_rows.scalars()}
    posts: dict[int, list[PostData]] = {game_id: [] for game_id in game_ids}
    for post in (
        await DatabaseSession.execute(select(Post).where(any_of(Post.game_id, game_ids)))
    ).scalars():
        posts[post.game_id].append(PostData.from_model(post))
    players_by_game, plays_by_game = await load_players(games)

    built: list[GameData] = []
    for game in games:
        guild = guilds[game.guild_xid]
        built.append(
            GameData.from_model(
                game,
                guild=GuildData.from_model(guild),
                channel=channels[game.channel_xid],
                posts=posts[game.id],
                players=[UserData.from_model(user) for user in players_by_game[game.id]],
                player_pins={play.user_xid: play.pin for play in plays_by_game[game.id]},
            ),
        )
    return built


async def game_to_data(game: Game) -> GameData:
    """Build `GameData` for one game; see `games_to_data`."""
    return (await games_to_data([game]))[0]


@tracer.wrap()
async def get(game_id: int) -> GameData | None:
    """Fetch the game data by game id."""
    game: Game | None = await DatabaseSession.get(Game, game_id)
    return await game_to_data(game) if game else None


@tracer.wrap()
async def get_many(game_ids: Sequence[int]) -> list[GameData]:
    """Fetch the data for every game with one of these ids, in id order; missing ids are skipped."""
    if not game_ids:
        return []
    result = await DatabaseSession.execute(
        select(Game).where(any_of(Game.id, list(game_ids))).order_by(Game.id),
    )
    return await games_to_data(result.scalars().all())


# How far ahead of our clock a report's time may be, to allow for the reporter's clock running
# a little fast. Anything later is refused: a game "started" far in the future would stay at the
# top of the public "started recently" lists for good, and one past year 9999 can be stored but
# can't be read back, which breaks every page that loads it.
REPORT_CLOCK_SKEW = timedelta(minutes=5)


def report_timestamp(
    metadata: dict[str, Any] | None,
    key: str = "reported_at",
) -> datetime | None:
    """
    Parse a report's `key` timestamp into a UTC datetime, or `None` if absent or invalid.

    A time later than `REPORT_CLOCK_SKEW` from now is invalid, as is one that can't be
    converted to UTC.
    """
    if not metadata:
        return None
    value = metadata.get(key)
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
        # Treat naive timestamps as UTC, and convert the rest, so every value is comparable
        # and stored with an offset PostgreSQL accepts.
        parsed = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except ValueError, OverflowError:
        return None
    if parsed > datetime.now(tz=UTC) + REPORT_CLOCK_SKEW:
        return None
    return parsed


class MetadataWrite(Enum):
    """The outcome of a `set_metadata` call."""

    APPLIED = "applied"
    """The report was stored."""

    STALE = "stale"
    """The game exists, but a newer report is already stored, so this one was ignored."""

    MISSING = "missing"
    """No such game."""


EMPTY_JSONB = sql_cast(literal("{}"), JSONB)


def metadata_write_value(metadata: dict[str, Any]) -> Any:
    """
    Build the SQL value for a metadata write, accumulating `links` instead of replacing it.

    Every key but `links` is last-write-wins. `links` is merged over what is already
    stored because each writer only knows about its own trackers -- Convoke reports
    `mythic_track`, SpellBot writes back `castlog` -- so a later report that simply
    does not mention a link must not drop it from the game detail page.
    """
    incoming = sql_cast(literal(json.dumps(metadata)), JSONB)
    stored_links = func.coalesce(
        func.jsonb_extract_path(Game.game_metadata, "links"),
        EMPTY_JSONB,
    )
    incoming_links = func.coalesce(func.jsonb_extract_path(incoming, "links"), EMPTY_JSONB)
    merged_links = func.nullif(
        stored_links.op("||", return_type=JSONB)(incoming_links),
        EMPTY_JSONB,
    )
    # When neither side has any links, `nullif` yields NULL and `jsonb_strip_nulls` reduces
    # `{"links": null}` to `{}`, so the merge becomes a no-op rather than storing an
    # explicit null under `links`.
    merge = func.jsonb_strip_nulls(func.jsonb_build_object("links", merged_links))
    return incoming.op("||", return_type=JSONB)(merge)


@tracer.wrap()
async def set_metadata(game_id: int, metadata: dict[str, Any]) -> MetadataWrite:
    """
    Store the post-game report metadata for a game, replacing any prior report.

    The store is last-write-wins (except for `links`, see `metadata_write_value`), but a
    report that is strictly older than the one already stored is ignored so a delayed
    write cannot clobber a newer, richer report (both the automatic match-end report and
    the richer post-game modal report race on this same row). The compare-and-set is done
    in a single conditional `UPDATE` so it stays atomic under concurrent writes.
    """
    new_ts = report_timestamp(metadata)
    conditions = [Game.id == game_id]
    if new_ts is not None:
        # `reported_at` is validated on write, so this cast never sees garbage. A row
        # with no stored timestamp (NULL) is always overwritten.
        stored_ts = sql_cast(
            func.jsonb_extract_path_text(Game.game_metadata, "reported_at"),
            TIMESTAMP(timezone=True),
        )
        conditions.append(or_(stored_ts.is_(None), stored_ts <= new_ts))
    result = await DatabaseSession.execute(
        update(Game).where(*conditions).values(game_metadata=metadata_write_value(metadata)),
    )
    await DatabaseSession.commit()
    if result.rowcount:
        return MetadataWrite.APPLIED
    # No row was updated: either the game does not exist, or a newer report already wins.
    # Distinguish so the caller can return 404 vs. accepted-and-ignored.
    if await DatabaseSession.scalar(select(Game.id).where(Game.id == game_id)) is None:
        return MetadataWrite.MISSING
    return MetadataWrite.STALE


def reported_xid(value: Any) -> int | None:
    """Parse a reported player's Discord ID, sent as a digit string or a number."""
    if isinstance(value, str) and DISCORD_XID.fullmatch(value):
        value = int(value)
    if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= MAX_XID:
        return value
    return None


def reported_player_xids(metadata: dict[str, Any]) -> set[int]:
    """Return the distinct Discord IDs of the players in a post-game report."""
    players = metadata.get("players")
    xids = (
        reported_xid(player.get("xid"))
        for player in (players if isinstance(players, list) else [])
        if isinstance(player, dict)
    )
    return {xid for xid in xids if xid is not None}


@tracer.wrap()
async def start_from_report(game_id: int, metadata: dict[str, Any]) -> None:
    """
    Start a game that was played without ever starting here, now that it has been reported.

    A Guild War game opens its Convoke table before it fills, so it can be played on Convoke
    while still pending here, or even after it expired. Its post-game report says when it
    started and who played. Each reported player SpellBot knows gets a play; players without
    a Discord ID, or unknown to SpellBot, can't be credited and are ignored. Anyone still
    queued for the game is dropped, since it's over.
    """
    game: Game | None = await DatabaseSession.get(Game, game_id)
    if game is None or game.started_at is not None:
        return
    game.status = GameStatus.STARTED.value
    game.started_at = report_timestamp(metadata, "started_at") or datetime.now(tz=UTC)
    game.deleted_at = None
    await DatabaseSession.execute(delete(Queue).where(Queue.game_id == game_id))
    if xids := reported_player_xids(metadata):
        known = await DatabaseSession.scalars(select(User.xid).where(any_of(User.xid, list(xids))))
        plays = [
            {"user_xid": xid, "game_id": game_id, "og_guild_xid": game.guild_xid}
            for xid in sorted(known)
        ]
        if plays:
            await DatabaseSession.execute(insert(Play).values(plays).on_conflict_do_nothing())
    await DatabaseSession.commit()


@tracer.wrap()
async def get_by_voice_xid(voice_xid: int) -> GameData | None:
    """Fetch the game data by associated discord voice channel id."""
    stmt = select(Game).where(Game.voice_xid == voice_xid)
    result = await DatabaseSession.execute(stmt)
    game: Game | None = result.scalar_one_or_none()
    return await game_to_data(game) if game else None


@tracer.wrap()
async def get_by_message_xid(message_xid: int) -> GameData | None:
    """Fetch the game data by associated discord message id."""
    stmt = select(Game).join(Post).where(Post.message_xid == message_xid)
    result = await DatabaseSession.execute(stmt)
    game: Game | None = result.scalar_one_or_none()
    return await game_to_data(game) if game else None


def to_ms(dt: datetime | None) -> float | None:
    """Convert a naive UTC datetime to millis since epoch, or `None`."""
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC).timestamp() * 1000


@tracer.wrap()
async def game_detail_view(game_id: int) -> dict[str, Any] | None:
    """
    Return a rich dictionary of all information associated with a game.

    Intended for the public game detail web page. Excludes the game `password`
    and per-play `pin` (both are secrets that gate verification). A pending blind
    game also leaves out who is queued, giving only how many, as its Discord post does.
    """
    game = (
        await DatabaseSession.execute(select(Game).where(Game.id == game_id))
    ).scalar_one_or_none()
    if game is None:
        return None

    guild = (
        await DatabaseSession.execute(select(Guild).where(Guild.xid == game.guild_xid))
    ).scalar_one_or_none()
    channel = (
        await DatabaseSession.execute(select(Channel).where(Channel.xid == game.channel_xid))
    ).scalar_one_or_none()

    posts = (
        (
            await DatabaseSession.execute(
                select(Post).where(Post.game_id == game_id).order_by(Post.message_xid),
            )
        )
        .scalars()
        .all()
    )

    plays = (
        (
            await DatabaseSession.execute(
                select(Play).where(Play.game_id == game_id).order_by(Play.user_xid),
            )
        )
        .scalars()
        .all()
    )

    queues = (
        (
            await DatabaseSession.execute(
                select(Queue).where(Queue.game_id == game_id).order_by(Queue.user_xid),
            )
        )
        .scalars()
        .all()
    )

    queued_count = len(queues)
    if game.blind and game.started_at is None:
        queues = []

    user_xids = {p.user_xid for p in plays} | {q.user_xid for q in queues}
    user_names: dict[int, str | None] = {}
    if user_xids:
        users = (
            (await DatabaseSession.execute(select(User).where(User.xid.in_(user_xids))))
            .scalars()
            .all()
        )
        user_names = {u.xid: u.name for u in users}

    return {
        "id": game.id,
        "status": GameStatus(game.status).name,
        "format": str(GameFormat(game.format)),
        "bracket": str(GameBracket(game.bracket)),
        "service": str(GameService(game.service)),
        "seats": game.seats,
        "locale": game.locale,
        "blind": game.blind,
        "rules": game.rules,
        "war_id": game.war_id,
        "war_title": game.war_title,
        "game_link": game.game_link,
        "voice_xid": game.voice_xid,
        "voice_invite_link": game.voice_invite_link,
        "created_at": to_ms(game.created_at),
        "updated_at": to_ms(game.updated_at),
        "started_at": to_ms(game.started_at),
        "deleted_at": to_ms(game.deleted_at),
        "metadata": game.game_metadata,
        "guild": {
            "xid": guild.xid if guild else game.guild_xid,
            "name": guild.name if guild else None,
            "show_links": guild.show_links if guild else False,
        },
        "channel": {
            "xid": channel.xid if channel else game.channel_xid,
            "name": channel.name if channel else None,
        },
        "posts": [
            {
                "guild_xid": post.guild_xid,
                "channel_xid": post.channel_xid,
                "message_xid": post.message_xid,
                "created_at": post.created_at,
                "updated_at": post.updated_at,
            }
            for post in posts
        ],
        "plays": [
            {
                "user_xid": play.user_xid,
                "user_name": user_names.get(play.user_xid),
                "og_guild_xid": play.og_guild_xid,
                "created_at": to_ms(play.created_at),
                "updated_at": to_ms(play.updated_at),
            }
            for play in plays
        ],
        "queued": [
            {
                "user_xid": queue.user_xid,
                "user_name": user_names.get(queue.user_xid),
                "og_guild_xid": queue.og_guild_xid,
            }
            for queue in queues
        ],
        "queued_count": queued_count,
    }


async def guild_detail_view(guild_xid: int) -> dict[str, Any] | None:
    """
    Return public guild info plus the channels that have game records.

    Intended for the public guild (server history) web page. Channels are
    ordered by most-recent activity and carry a count of games. This matches the
    channel records page's notion of a "record": a game with a post in that
    channel. Returns `None` when the guild is unknown.
    """
    guild = (
        await DatabaseSession.execute(select(Guild).where(Guild.xid == guild_xid))
    ).scalar_one_or_none()
    if guild is None:
        return None

    games_count = func.count(func.distinct(Game.id)).label("games")
    last_updated_at = func.max(Game.updated_at).label("last_updated_at")
    rows = (
        await DatabaseSession.execute(
            select(
                Channel.xid,
                Channel.name,
                games_count,
                last_updated_at,
            )
            .select_from(Game)
            .join(Post, Post.game_id == Game.id)
            .join(Channel, Channel.xid == Game.channel_xid)
            .where(Game.guild_xid == guild_xid)
            .group_by(Channel.xid, Channel.name)
            .order_by(last_updated_at.desc()),
        )
    ).all()

    return {
        "guild": {
            "xid": guild.xid,
            "name": guild.name,
            "promote": guild.promote,
        },
        "channels": [
            {
                "xid": int(row[0]),
                "name": row[1],
                "games": int(row[2]),
                "last_updated_at": to_ms(row[3]),
            }
            for row in rows
        ],
    }


@tracer.wrap()
async def add_player(game_data: GameData, player_xid: int) -> GameData | None:
    """
    Add the player with the given id to the given game.

    Returns `None` if the game is already full.
    """
    players: int = (
        await DatabaseSession.execute(
            select(func.count()).select_from(Queue).where(Queue.game_id == game_data.id),
        )
    ).scalar() or 0
    if players + 1 > game_data.seats:
        logger.warning("User tried to join a game that is already full.")
        return None

    # upsert into queues
    await DatabaseSession.execute(
        insert(Queue)
        .values(
            [
                {
                    "user_xid": player_xid,
                    "game_id": game_data.id,
                    "og_guild_xid": game_data.guild_xid,
                },
            ],
        )
        .on_conflict_do_nothing(),
    )
    await DatabaseSession.commit()

    # This operation should "dirty" the Game, so we need to update its updated_at.
    query = (
        update(Game)
        .where(Game.id == game_data.id)
        .values(updated_at=datetime.now(tz=UTC))
        .returning(Game)
        .execution_options(synchronize_session="fetch")
    )
    result = await DatabaseSession.execute(query)
    updated_game: Game = result.scalars().one()
    await DatabaseSession.commit()
    return await game_to_data(updated_game)


@tracer.wrap()
async def upsert(
    *,
    guild_xid: int,
    channel_xid: int,
    author_xid: int,
    friends: list[int],
    criteria: GameCriteria,
    modes: ChannelModes,
    locale: str,
    create_new: bool = False,
) -> tuple[bool, GameData]:
    """Join the author and friends to a pending game matching `criteria`, or create one."""
    existing_game: Game | None = None
    if not create_new:
        existing_game = await find_existing(
            guild_xid=guild_xid,
            channel_xid=channel_xid,
            joiners=[author_xid, *friends],
            criteria=criteria,
            enforce_blocks=not modes.to_mode,
        )

    new: bool
    game: Game
    if existing_game:
        game = existing_game
        new = False
    else:
        game = Game(
            guild_xid=guild_xid,
            channel_xid=channel_xid,
            seats=criteria.seats,
            rules=criteria.rules,
            format=criteria.format,
            bracket=criteria.bracket,
            service=criteria.service,
            war_id=criteria.war_id,
            war_title=criteria.war_title,
            blind=modes.blind,
            to_mode=modes.to_mode,
            competitive_mode=modes.competitive_mode,
            locale=locale,
        )
        DatabaseSession.add(game)
        await DatabaseSession.commit()
        new = True

    # upsert into queues
    user_xids = [*friends, author_xid]
    await DatabaseSession.execute(
        insert(Queue)
        .values(
            [
                {
                    "user_xid": xid,
                    "game_id": game.id,
                    "og_guild_xid": guild_xid,
                }
                for xid in user_xids
            ],
        )
        .on_conflict_do_nothing(),
    )
    await DatabaseSession.commit()

    return new, await game_to_data(game)


async def find_existing(
    *,
    guild_xid: int,
    channel_xid: int,
    joiners: list[int],
    criteria: GameCriteria,
    enforce_blocks: bool,
) -> Game | None:
    """
    Find the oldest pending game matching `criteria` with room for all of `joiners`.

    When `enforce_blocks` is set, games where a joiner and a queued player have blocked one
    another (in either direction) are skipped. A game's blind and competitive modes and its
    locale are deliberately not matched on: they follow the channel, not the player.
    """
    war_filter = (
        Game.war_id == criteria.war_id if criteria.war_id is not None else Game.war_id.is_(None)
    )
    player_count = count(Queue.user_xid).over(partition_by=Game.id)
    inner = (
        select(
            Game,
            Queue.user_xid,
            player_count.label("player_count"),
        )
        .join(Queue, isouter=True)
        .filter(
            and_(
                Game.guild_xid == guild_xid,
                Game.channel_xid == channel_xid,
                Game.seats == criteria.seats,
                Game.rules == criteria.rules,
                Game.format == criteria.format,
                Game.bracket == criteria.bracket,
                Game.service == criteria.service,
                war_filter,
                Game.status == GameStatus.PENDING.value,
                Game.deleted_at.is_(None),
            ),
        )
        .group_by(*Game.__table__.c, Queue.user_xid)
        .order_by(asc(Game.updated_at))
        .alias("inner")
    )
    outer = aliased(Game, inner)
    found_game_stmt = select(outer).where(
        or_(
            column("player_count") == 0,
            and_(
                column("player_count") > 0,
                column("player_count") <= criteria.seats - len(joiners),
            ),
        ),
    )
    found_games = (await DatabaseSession.execute(found_game_stmt)).scalars().all()
    if not enforce_blocks or not found_games:
        return found_games[0] if found_games else None

    # Every block between a joiner and anyone else, in either direction, in one query.
    blocks = (
        await DatabaseSession.execute(
            select(Block.user_xid, Block.blocked_user_xid).where(
                or_(any_of(Block.user_xid, joiners), any_of(Block.blocked_user_xid, joiners)),
            ),
        )
    ).all()
    joiner_xids = set(joiners)
    conflicts = {blocked if blocker in joiner_xids else blocker for blocker, blocked in blocks}
    if not conflicts:
        return found_games[0]

    # The queued players of every candidate game, in one query.
    queued: dict[int, set[int]] = {}
    for game_id, user_xid in (
        await DatabaseSession.execute(
            select(Queue.game_id, Queue.user_xid).where(
                any_of(Queue.game_id, [game.id for game in found_games]),
            ),
        )
    ).all():
        queued.setdefault(game_id, set()).add(user_xid)

    # The oldest game where no queued player and joiner have blocked one another.
    return next((game for game in found_games if not queued.get(game.id, set()) & conflicts), None)


@tracer.wrap()
async def add_post(
    game_data: GameData,
    guild_xid: int,
    channel_xid: int,
    message_xid: int,
) -> GameData:
    """Associate the given game with the given Discord post metadata."""
    query = (
        insert(Post)
        .values(
            [
                {
                    "game_id": game_data.id,
                    "guild_xid": guild_xid,
                    "channel_xid": channel_xid,
                    "message_xid": message_xid,
                },
            ],
        )
        .on_conflict_do_nothing()
        .returning(Post)
    )
    result = await DatabaseSession.execute(query)
    new_post: Post | None = result.scalars().one_or_none()
    await DatabaseSession.commit()
    if new_post is not None:
        game_data.posts.append(PostData.from_model(new_post))
    return game_data


@tracer.wrap()
async def other_game_ids(game_data: GameData) -> list[int]:
    """Return the id of any other games with overlapping players."""
    player_xids = [player.xid for player in game_data.players]
    rows = (
        await DatabaseSession.execute(
            select(Queue.game_id).where(
                any_of(Queue.user_xid, player_xids),
                Queue.game_id != game_data.id,
            ),
        )
    ).all()
    return [int(row[0]) for row in rows if row[0]]


@tracer.wrap()
async def shrink_game(game_data: GameData) -> GameData:
    """Shrink the number of seats in a game to the current number of players."""
    query = (
        update(Game)
        .where(Game.id == game_data.id)
        .values(seats=len(game_data.players))
        .returning(Game)
    )
    result = await DatabaseSession.execute(query)
    updated_game: Game = result.scalars().one()
    await DatabaseSession.commit()
    return await game_to_data(updated_game)


def set_game_link(game: Game, details: GameLinkDetails) -> None:
    """Store a game link and the details that came with it on the game."""
    assert len(details.link or "") <= MAX_GAME_LINK_LEN
    game.game_link = details.link  # column is "game_link" for legacy reasons
    game.password = details.password
    game.convoke_guild_name = details.convoke_guild_name
    game.convoke_guild_url = details.convoke_guild_url


@tracer.wrap()
async def attach_game_link(
    game_data: GameData,
    details: GameLinkDetails,
) -> GameData:
    """Store a generated game link without starting the SpellBot queue."""
    game: Game = await DatabaseSession.get(Game, game_data.id)  # TODO: Refactor to avoid fetch?
    set_game_link(game, details)
    await DatabaseSession.commit()
    return await game_to_data(game)


@tracer.wrap()
async def make_ready(
    game_data: GameData,
    details: GameLinkDetails,
    pins: dict[int, str],
) -> GameData:
    """Start the pending game."""
    game: Game = await DatabaseSession.get(Game, game_data.id)  # TODO: Refactor to avoid fetch?
    queues: list[QueueData] = [
        QueueData.from_model(queue)
        for queue in (await DatabaseSession.execute(select(Queue).where(Queue.game_id == game.id)))
        .scalars()
        .all()
    ]

    # update game's state
    set_game_link(game, details)
    game.status = GameStatus.STARTED.value
    game.started_at = datetime.now(tz=UTC)

    if not queues:  # Not sure this is possible, but just in case.
        await DatabaseSession.commit()
        return await game_to_data(game)

    # upsert into plays
    await DatabaseSession.execute(
        insert(Play)
        .values(
            [
                {
                    "user_xid": queue.user_xid,
                    "game_id": game.id,
                    "og_guild_xid": queue.og_guild_xid,
                    "pin": pins[queue.user_xid],
                }
                for queue in queues
            ],
        )
        .on_conflict_do_nothing(),
    )

    # upsert into user_awards
    await DatabaseSession.execute(
        insert(UserAward)
        .values(
            [
                {
                    "guild_xid": game.guild_xid,
                    "user_xid": queue.user_xid,
                }
                for queue in queues
            ],
        )
        .on_conflict_do_nothing(),
    )

    # drop the players from any other queues
    player_xids = [queue.user_xid for queue in queues]
    await DatabaseSession.execute(
        delete(Queue)
        .where(any_of(Queue.user_xid, player_xids))
        .execution_options(synchronize_session=False),
    )

    await DatabaseSession.commit()
    return await game_to_data(game)


@tracer.wrap()
async def set_voice(
    game_data: GameData,
    *,
    voice_xid: int,
    voice_invite_link: str | None = None,
) -> GameData:
    """Assign the given voice channel information to the given game."""
    query = (
        update(Game)
        .where(Game.id == game_data.id)
        .values(voice_xid=voice_xid, voice_invite_link=voice_invite_link)
        .returning(Game)
    )
    result = await DatabaseSession.execute(query)
    updated_game: Game = result.scalars().one()
    await DatabaseSession.commit()
    return await game_to_data(updated_game)


@tracer.wrap()
async def blocked(game_data: GameData, user_xid: int) -> bool:
    """Return True iff the given user should not be allowed in the given game."""
    users_author_has_blocked = [
        row.blocked_user_xid
        for row in (await DatabaseSession.execute(select(Block).where(Block.user_xid == user_xid)))
        .scalars()
        .all()
    ]
    users_who_blocked_author = [
        row.user_xid
        for row in (
            await DatabaseSession.execute(select(Block).where(Block.blocked_user_xid == user_xid))
        )
        .scalars()
        .all()
    ]
    player_xids = [player.xid for player in game_data.players]
    if any(xid in player_xids for xid in users_author_has_blocked):
        return True
    return any(xid in player_xids for xid in users_who_blocked_author)


@tracer.wrap()
async def games_pending_notification() -> list[GameData]:
    """
    Return pending games eligible for alert notification.

    Games are eligible when they are not started, not deleted, have not yet
    been notified, are at least NOTIFY_GAMES_DELAY_M minutes old, and still
    have at least one open seat.
    """
    cutoff = datetime.now(tz=UTC) - timedelta(minutes=settings.NOTIFY_GAMES_DELAY_M)
    records: Sequence[Game] = (
        (
            await DatabaseSession.execute(
                select(Game)
                .join(Queue, isouter=True)
                .where(
                    Game.status == GameStatus.PENDING.value,
                    Game.deleted_at.is_(None),
                    Game.started_at.is_(None),
                    Game.notified_at.is_(None),
                    Game.created_at <= cutoff,
                )
                .group_by(*Game.__table__.c)
                .having(func.count(Queue.game_id) < Game.seats),
            )
        )
        .scalars()
        .all()
    )
    return await games_to_data(records)


async def inactive_games(guild_xid: int | None = None) -> list[GameData]:
    """Return any games that should be considered abandoned for inactivity."""
    limit = datetime.now(tz=UTC) - timedelta(minutes=settings.EXPIRE_TIME_M)
    filters = [
        Game.status == GameStatus.PENDING.value,
        Game.deleted_at.is_(None),
    ]
    if guild_xid:
        filters.append(Game.guild_xid == guild_xid)
    records: Sequence[Game] = (
        (
            await DatabaseSession.execute(
                select(Game)
                .join(Queue, isouter=True)
                .where(*filters)
                .group_by(*Game.__table__.c)
                .having(
                    or_(
                        Game.updated_at <= limit,
                        func.count(Queue.game_id) == 0,
                    ),
                ),
            )
        )
        .scalars()
        .all()
    )
    return await games_to_data(records)


@tracer.wrap()
async def delete_games(game_ids: list[int]) -> int:
    """Delete the games with the given ids."""
    query = update(Game).where(any_of(Game.id, game_ids)).values(deleted_at=datetime.now(tz=UTC))
    await DatabaseSession.execute(query)
    result = await DatabaseSession.execute(
        delete(Queue)
        .where(any_of(Queue.game_id, game_ids))
        .execution_options(synchronize_session=False),
    )
    dequeued = result.rowcount
    logger.info("dequeued %s players from games %s", dequeued, game_ids)
    await DatabaseSession.commit()
    return dequeued


@tracer.wrap()
async def message_xids(game_ids: list[int]) -> list[int]:
    """Return the discord post message ids for the given game ids."""
    query = select(Post.message_xid).where(any_of(Post.game_id, game_ids))
    rows = (await DatabaseSession.execute(query)).all()
    return [int(row[0]) for row in rows if row[0]]


@tracer.wrap()
async def dequeue_players(player_xids: list[int]) -> list[int]:
    """Remove the given players from any queues that they're in; returns changed game ids."""
    queues = (
        (await DatabaseSession.execute(select(Queue).where(any_of(Queue.user_xid, player_xids))))
        .scalars()
        .all()
    )
    game_ids = {cast("int", queue.game_id) for queue in queues}
    for queue in queues:
        await DatabaseSession.delete(queue)
    await DatabaseSession.commit()
    return list(game_ids)


@tracer.wrap()
async def get_last_game(user_xid: int, guild_xid: int) -> GameData | None:
    """Get the last game played by the given user in the given guild."""
    stmt = (
        select(Game)
        .where(
            Game.guild_xid == guild_xid,
            Game.status == GameStatus.STARTED.value,
            Game.deleted_at.is_(None),
            Play.user_xid == user_xid,
        )
        .join(Play)
        .order_by(Game.created_at.desc())
    )
    last_game = (await DatabaseSession.execute(stmt)).scalars().first()
    return await game_to_data(last_game) if last_game else None


# A helper function for Convoke game creation. Would be nice to refactor to remove!
@tracer.wrap()
async def player_convoke_data(game_id: int) -> list[PlayerDataDict]:
    """Return the player data for the given game id."""
    stmt = select(Game).where(Game.id == game_id)
    game = (await DatabaseSession.execute(stmt)).scalars().first()
    if not game:
        return []
    return [PlayerDataDict(xid=p.xid, name=p.name) for p in await game_players(game)]
