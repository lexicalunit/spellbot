# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import csv
import io
import logging
from contextlib import aclosing, suppress
from datetime import UTC, date, datetime, timedelta
from enum import Enum, auto
from typing import Any, NamedTuple
from urllib.parse import quote, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiohttp_jinja2
from aiohttp import web

from spellbot import audit, services
from spellbot.database import release_connection
from spellbot.enums import (
    GAME_BRACKET_ORDER,
    GAME_FORMAT_ORDER,
    GAME_SERVICE_ORDER,
    MAX_SEATS,
    MIN_SEATS,
    VALID_BRACKETS,
    VALID_FORMATS,
    VALID_SERVICES,
)
from spellbot.models import Channel, Guild, GuildAward, User, column_length, web_editable_docs
from spellbot.services.plays import (
    CHANNEL_PAGE_SIZE,
    CHANNEL_RECORDS_SORT_COLUMNS,
    USER_PAGE_SIZE,
    USER_RECORDS_SORT_COLUMNS,
    RecordFilters,
)
from spellbot.settings import settings
from spellbot.web.api.admin_auth import is_owner_request
from spellbot.web.api.moderation import award_role_is_privileged, viewer_is_moderator
from spellbot.web.api.oauth import safe_relative_path
from spellbot.web.api.viewer_auth import get_viewer
from spellbot.web.tools import (
    is_crawler,
    parse_id,
    parse_page,
    rate_limited,
    redirect,
    route_id,
    shared_slot,
    too_many_requests,
    web_endpoint,
)

logger = logging.getLogger(__name__)

routes = web.RouteTableDef()

# Per-IP limits per minute (`TIME_WINDOW`) on the pages that run record queries shaped by
# the visitor's filters. Plenty for someone browsing, but they stop a script hammering them.
RECORD_PAGE_RATE_LIMIT = 60
EXPORT_RATE_LIMIT = 10

# An export fetches a whole history at once, so each process runs only a couple at a time;
# its database pool is only `DATABASE_POOL_SIZE + DATABASE_POOL_MAX_OVERFLOW` connections.
# Requests beyond that get a 503 right away instead of queueing.
export_slots = asyncio.Semaphore(2)
EXPORT_BUSY_RETRY_AFTER_S = 5

# A busy channel's export can take many seconds of CPU, which all the web processes share, so
# channel exports are also limited across all of them. A slot frees itself after the TTL in
# case its process is killed; the load balancer gives up on a silent response before then.
CHANNEL_EXPORT_SLOTS = 2
CHANNEL_EXPORT_SLOT_TTL_S = 120

# Exports are sent in chunks of this many CSV lines. Chunks this big are also compressed off
# the event loop, which aiohttp doesn't do for a line at a time.
EXPORT_CHUNK_LINES = 1000

# Set when an export starts downloading, so the page's export button knows to stop showing
# that it's being prepared. Must match the name in `record_base.html.j2`.
EXPORT_STARTED_COOKIE = "export_started"
EXPORT_STARTED_COOKIE_MAX_AGE_S = 60

# Real UTC offsets run from -14 to +12 hours; a `timezone_offset` cookie past a day is junk.
MAX_TZ_OFFSET_M = 24 * 60

VALID_SORT_DIRS = frozenset({"asc", "desc"})
DEFAULT_SORT_BY = "updated_at"
DEFAULT_SORT_DIR = "desc"

USER_EXPORT_HEADER = [
    "Game",
    "Time",
    "Guild",
    "Channel",
    "Format",
    "Seats",
    "Bracket",
    "Locale",
    "Link",
    "Players",
]

CHANNEL_EXPORT_HEADER = [
    "Game",
    "Time",
    "Guild",
    "Channel",
    "Format",
    "Seats",
    "Bracket",
    "Locale",
    "Link",
    "User Name",
    "User ID",
]


class RecordKind(Enum):
    CHANNEL = auto()
    USER = auto()


class Opts(NamedTuple):
    guild_xid: int | None
    target_xid: int
    page: int
    tz_offset: int | None
    tz_name: str | None
    filters: RecordFilters
    raw_filters: dict[str, Any]


def parse_int_list(values: list[str]) -> list[int]:
    """Parse a list of repeated query-string values into a list of ints, skipping junk."""
    out: list[int] = []
    for raw in values:
        for part in raw.split(","):
            token = part.strip()
            if not token:
                continue
            with suppress(ValueError):
                out.append(int(token))
    return out


def parse_local_date(value: str | None) -> date | None:
    """Parse a `YYYY-MM-DD` date string; return None for missing/invalid input."""
    if not value:
        return None
    with suppress(ValueError):
        return date.fromisoformat(value)
    return None


def local_day_to_utc(d: date, tz_offset: int | None, *, end_of_day: bool) -> datetime | None:
    """
    Convert a viewer's local-calendar date into a UTC datetime boundary.

    `tz_offset` is the JavaScript convention (minutes west of UTC); a positive value
    such as `480` means the viewer is at UTC-8. When `end_of_day` is True, the
    boundary is the exclusive end-of-day (start of the next day) so date filters can
    be expressed as half-open ranges.

    Returns None when the boundary falls outside the dates Python can represent (such
    as the end of `9999-12-31`). Such a date excludes nothing, so no boundary is needed.
    """
    base = datetime(d.year, d.month, d.day, tzinfo=UTC)
    try:
        if end_of_day:
            base += timedelta(days=1)
        if tz_offset is not None:
            base += timedelta(minutes=tz_offset)
    except OverflowError:
        return None
    return base


def parse_filters(
    request: web.Request,
    kind: RecordKind,
    tz_offset: int | None,
) -> tuple[RecordFilters, dict[str, Any]]:
    """Parse filter / sort query parameters into a `RecordFilters` plus raw form values."""
    q = request.query
    raw: dict[str, Any] = {
        "with_player": q.get("with_player", "").strip(),
        "guild": q.get("guild", "").strip(),
        "formats": parse_int_list(q.getall("formats", [])),
        "brackets": parse_int_list(q.getall("brackets", [])),
        "from": q.get("from", "").strip(),
        "to": q.get("to", "").strip(),
    }

    valid_sort = (
        USER_RECORDS_SORT_COLUMNS if kind is RecordKind.USER else CHANNEL_RECORDS_SORT_COLUMNS
    )
    sort_by = q.get("sort", DEFAULT_SORT_BY)
    if sort_by not in valid_sort:
        sort_by = DEFAULT_SORT_BY
    sort_dir = q.get("dir", DEFAULT_SORT_DIR).lower()
    if sort_dir not in VALID_SORT_DIRS:
        sort_dir = DEFAULT_SORT_DIR
    raw["sort"] = sort_by
    raw["dir"] = sort_dir

    with_player_xid: int | None = None
    with_player_name: str | None = None
    if raw["with_player"]:
        with suppress(ValueError):
            with_player_xid = int(raw["with_player"])
        if with_player_xid is None:
            with_player_name = raw["with_player"]

    guild_xid_filter: int | None = None
    guild_name_filter: str | None = None
    if kind is RecordKind.USER and raw["guild"]:
        with suppress(ValueError):
            guild_xid_filter = int(raw["guild"])
        if guild_xid_filter is None:
            guild_name_filter = raw["guild"]

    from_date = parse_local_date(raw["from"])
    to_date = parse_local_date(raw["to"])
    from_utc = local_day_to_utc(from_date, tz_offset, end_of_day=False) if from_date else None
    to_utc = local_day_to_utc(to_date, tz_offset, end_of_day=True) if to_date else None

    return RecordFilters(
        with_player_xid=with_player_xid,
        with_player_name=with_player_name,
        guild_xid=guild_xid_filter,
        guild_name=guild_name_filter,
        formats=raw["formats"],
        brackets=raw["brackets"],
        from_utc=from_utc,
        to_utc=to_utc,
        sort_by=sort_by,
        sort_dir=sort_dir,
    ), raw


async def parse_opts(request: web.Request, kind: RecordKind) -> Opts:
    """Parse out the request options from web request object."""
    if kind is RecordKind.CHANNEL:
        guild_xid: int | None = route_id(request, "guild")
        target_xid = route_id(request, "channel")
    else:
        guild_xid = None
        target_xid = route_id(request, "user")

    page = parse_page(request.query.get("page"))

    tz_offset, tz_name = viewer_timezone(request)
    filters, raw_filters = parse_filters(request, kind, tz_offset)

    return Opts(
        guild_xid=guild_xid,
        target_xid=target_xid,
        page=page,
        tz_offset=tz_offset,
        tz_name=tz_name,
        filters=filters,
        raw_filters=raw_filters,
    )


def build_query_string(raw_filters: dict[str, Any], *, page: int | None) -> str:
    """Build a query string preserving filters, optionally setting `page`."""
    parts: list[tuple[str, str]] = []
    for key in ("with_player", "guild", "from", "to"):
        value = raw_filters.get(key)
        if value:
            parts.append((key, value))
    parts.extend(("formats", str(value)) for value in raw_filters.get("formats") or [])
    parts.extend(("brackets", str(value)) for value in raw_filters.get("brackets") or [])
    if raw_filters.get("sort") and raw_filters["sort"] != DEFAULT_SORT_BY:
        parts.append(("sort", raw_filters["sort"]))
    if raw_filters.get("dir") and raw_filters["dir"] != DEFAULT_SORT_DIR:
        parts.append(("dir", raw_filters["dir"]))
    if page is not None and page > 0:
        parts.append(("page", str(page)))
    return f"?{urlencode(parts)}" if parts else ""


def sort_choices(kind: RecordKind) -> list[dict[str, str]]:
    """Build the list of sortable column labels for the templates."""
    if kind is RecordKind.USER:
        keys = list(USER_RECORDS_SORT_COLUMNS.keys())
    else:
        keys = list(CHANNEL_RECORDS_SORT_COLUMNS.keys())
    labels = {
        "id": "Game",
        "updated_at": "Time",
        "guild_name": "Guild",
        "format": "Format",
        "seats": "Seats",
        "bracket": "Bracket",
    }
    return [{"key": k, "label": labels.get(k, k)} for k in keys]


def format_choices() -> list[dict[str, Any]]:
    return [{"value": f.value, "label": str(f)} for f in GAME_FORMAT_ORDER]


def bracket_choices() -> list[dict[str, Any]]:
    return [{"value": b.value, "label": str(b)} for b in GAME_BRACKET_ORDER]


def service_choices() -> list[dict[str, Any]]:
    return [{"value": s.value, "label": str(s)} for s in GAME_SERVICE_ORDER]


# The seat counts offered in the channel settings form and accepted on submit.
SEAT_CHOICES = list(range(MIN_SEATS, MAX_SEATS + 1))
VALID_SEATS = frozenset(SEAT_CHOICES)


def form_bool(form: Any, name: str) -> bool:
    """Interpret a checkbox field: present (checked) is True, absent is False."""
    return form.get(name) is not None


def form_str(form: Any, name: str, max_len: int | None) -> str:
    """Read a trimmed string field, truncated to `max_len` when provided."""
    value = (form.get(name) or "").strip()
    return value[:max_len] if max_len else value


def form_choice(form: Any, name: str, valid: frozenset[int]) -> int | None:
    """Read an integer enum field, returning None when missing or out of range."""
    raw = form.get(name)
    if raw is None:
        return None
    try:
        value = int(raw)
    except TypeError, ValueError:
        return None
    return value if value in valid else None


def parse_channel_settings(form: Any) -> dict[str, Any]:
    """Coerce + validate a channel settings form into a column->value mapping."""
    values: dict[str, Any] = {
        "voice_invite": form_bool(form, "voice_invite"),
        "delete_expired": form_bool(form, "delete_expired"),
        "blind_games": form_bool(form, "blind_games"),
        "to_mode": form_bool(form, "to_mode"),
        "competitive_mode": form_bool(form, "competitive_mode"),
        "motd": form_str(form, "motd", column_length(Channel.motd)),
        "extra": form_str(form, "extra", column_length(Channel.extra)),
        "voice_category": form_str(
            form,
            "voice_category",
            column_length(Channel.voice_category),
        ),
    }
    if (seats := form_choice(form, "default_seats", VALID_SEATS)) is not None:
        values["default_seats"] = seats
    if (fmt := form_choice(form, "default_format", VALID_FORMATS)) is not None:
        values["default_format"] = fmt
    if (bracket := form_choice(form, "default_bracket", VALID_BRACKETS)) is not None:
        values["default_bracket"] = bracket
    if (service := form_choice(form, "default_service", VALID_SERVICES)) is not None:
        values["default_service"] = service
    return values


def parse_guild_settings(form: Any) -> dict[str, Any]:
    """Coerce + validate a guild settings form into a column->value mapping."""
    return {
        "show_links": form_bool(form, "show_links"),
        "voice_create": form_bool(form, "voice_create"),
        "use_max_bitrate": form_bool(form, "use_max_bitrate"),
        "enable_mythic_track": form_bool(form, "enable_mythic_track"),
        "show_convoke_guild": form_bool(form, "show_convoke_guild"),
        "motd": form_str(form, "motd", column_length(Guild.motd)),
        "suggest_voice_category": form_str(
            form,
            "suggest_voice_category",
            column_length(Guild.suggest_voice_category),
        ),
    }


AWARD_ROLE_MAX = column_length(GuildAward.role)
AWARD_MESSAGE_MAX = column_length(GuildAward.message)


def award_help() -> dict[str, str]:
    """Per-field help text for the award form, taken from the model column docs."""
    return {column.name: column.doc for column in GuildAward.__table__.columns if column.doc}


# Award validation errors are surfaced via an `award_error` query parameter on a redirect back to
# the guild page. As with block errors, the redirect only ever carries one of these fixed *codes*;
# the page maps the code to a server-controlled message and ignores anything not in this allow-list,
# so no user-supplied text is ever reflected into the URL or the page.
AWARD_ERRORS = {
    "no_role": "An award needs a role to give or take.",
    "message_too_long": f"An award message can't be longer than {AWARD_MESSAGE_MAX} characters.",
    "bad_count": "An award needs a whole number of games.",
    "zero_count": "An award can't be given for fewer than 1 game.",
    "privileged_role": (
        "An award can't give or take a role with moderator powers, such as Administrator,"
        " Ban Members or Manage Roles, or a SpellBot admin or moderator role."
    ),
}


def parse_award_form(form: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Coerce + validate an award form. Returns `(values, None)` or `(None, error_code)`."""
    role = form_str(form, "role", AWARD_ROLE_MAX).lstrip("@")
    if not role:
        return None, "no_role"
    message = form_str(form, "message", None)
    if len(message) > AWARD_MESSAGE_MAX:
        return None, "message_too_long"
    raw_count = (form.get("count") or "").strip()
    try:
        count = int(raw_count)
    except TypeError, ValueError:
        return None, "bad_count"
    if count < 1:
        return None, "zero_count"
    return {
        "count": count,
        "role": role,
        "message": message,
        "repeating": form_bool(form, "repeating"),
        "remove": form_bool(form, "remove"),
    }, None


async def request_is_moderator(request: web.Request, guild_xid: int) -> bool:
    """Return True when the request's logged-in viewer moderates `guild_xid`."""
    _, is_moderator = await viewer_access(request, guild_xid)
    return is_moderator


async def viewer_access(request: web.Request, guild_xid: int) -> tuple[bool, bool]:
    """Return `(is_logged_in, is_moderator)` for the request's viewer w.r.t. `guild_xid`."""
    viewer_xid, _ = await get_viewer(request)
    if viewer_xid is None:
        return False, False
    return True, await viewer_is_moderator(viewer_xid, guild_xid)


def login_url(request: web.Request) -> str:
    """Build a viewer login URL that returns to the current page after authenticating."""
    # Routes through the single, page-agnostic `/login` entry point (one OAuth redirect
    # URI for the whole site). `next` is validated again where it is consumed (see
    # `viewer_auth`), but sanitize the current path here too so a hostile request target
    # can never seed an open redirect. Path only — no query — to match the shared header.
    next_path = safe_relative_path(request.path) or "/"
    return f"/login?next={quote(next_path, safe='')}"


def known_zone(name: str) -> bool:
    """Whether `name` is a time zone Python knows, such as `America/New_York`."""
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        return False
    return True


def viewer_timezone(request: web.Request) -> tuple[int | None, str | None]:
    """
    Return the viewer's UTC offset (in minutes) and timezone name, from their cookies.

    The page's script sets both cookies, but a visitor can send anything. Either comes back
    None when it isn't a real offset or time zone, since date math on one would fail.
    """
    tz_offset: int | None = None
    with suppress(ValueError):
        offset = int(request.cookies.get("timezone_offset") or "")
        if abs(offset) <= MAX_TZ_OFFSET_M:
            tz_offset = offset
    tz_name = request.cookies.get("timezone_name")
    return tz_offset, tz_name if tz_name and known_zone(tz_name) else None


async def moderated_route(request: web.Request, *extra_ids: str) -> tuple[int, ...] | web.Response:
    """
    Parse the route's guild (and `extra_ids`) and require the viewer to moderate that guild.

    Returns the parsed ids, guild first, or the 404 or 403 response to send instead.
    """
    try:
        ids = tuple(route_id(request, name) for name in ("guild", *extra_ids))
    except KeyError, ValueError:
        return web.Response(status=404)
    if not await request_is_moderator(request, ids[0]):
        return web.Response(status=403, text="Forbidden")
    return ids


async def moderated_channel_route(request: web.Request) -> tuple[int, int] | web.Response:
    """
    Like `moderated_route` for a channel route, also requiring the channel to be in the guild.

    Moderating the guild in the URL says nothing about a channel id from another guild, so
    without this a moderator of any guild could change or forget any guild's channel.
    """
    ids = await moderated_route(request, "channel")
    if isinstance(ids, web.Response):
        return ids
    guild_xid, channel_xid = ids
    if not await services.channels.in_guild(guild_xid, channel_xid):
        return web.Response(status=404)
    return guild_xid, channel_xid


async def require_moderator_page(request: web.Request, guild_xid: int) -> web.Response | None:
    """For a moderator-only page: send a logged-out viewer to log in, and refuse anyone else."""
    is_logged_in, is_moderator = await viewer_access(request, guild_xid)
    if not is_logged_in:
        return redirect(login_url(request))
    if not is_moderator:
        return web.Response(status=403, text="Forbidden")
    return None


async def impl(request: web.Request, kind: RecordKind) -> web.Response:
    if await rate_limited(request, f"records:{request.remote}", limit=RECORD_PAGE_RATE_LIMIT):
        return too_many_requests()
    try:
        opts = await parse_opts(request, kind)
    except ValueError:
        return web.Response(status=404)

    if kind is RecordKind.CHANNEL:
        assert opts.guild_xid is not None
        result = await services.plays.channel_records(
            guild_xid=opts.guild_xid,
            channel_xid=opts.target_xid,
            page=opts.page,
            opts=opts.filters,
        )
    else:
        result = await services.plays.user_records(
            user_xid=opts.target_xid,
            page=opts.page,
            opts=opts.filters,
        )

    if result is None:
        return web.Response(status=404)
    records, total = result

    viewer_xid, _ = await get_viewer(request)
    channel = None
    is_logged_in = False
    is_moderator = False
    is_own_profile = False
    blocked_users: list[Any] = []
    if kind is RecordKind.CHANNEL:
        assert opts.guild_xid is not None
        guild = await services.guilds.get(opts.guild_xid)
        guild_name = guild.name if guild else None
        channel = await services.channels.select(opts.target_xid)
        target_name = channel.name if channel else None
        page_size = CHANNEL_PAGE_SIZE
        is_logged_in, is_moderator = await viewer_access(request, opts.guild_xid)
    else:
        guild_name = None
        user = await services.users.get(opts.target_xid)
        target_name = user.name if user else None
        page_size = USER_PAGE_SIZE
        is_logged_in = viewer_xid is not None
        is_own_profile = viewer_xid == opts.target_xid
        if is_own_profile:
            blocked_users = await services.users.blocklist(opts.target_xid)

    has_next = (opts.page + 1) * page_size < total
    prev_qs = build_query_string(opts.raw_filters, page=max(opts.page - 1, 0))
    next_qs = build_query_string(opts.raw_filters, page=opts.page + 1)
    export_qs = build_query_string(opts.raw_filters, page=None)

    path = f"{'channel' if kind is RecordKind.CHANNEL else 'user'}_record.html.j2"
    context = {
        "records": records,
        "total": total,
        "tz_offset": opts.tz_offset,
        "tz_name": opts.tz_name,
        "guild_xid": opts.guild_xid,
        "guild_name": guild_name,
        "viewer_xid": viewer_xid,
        "target_xid": opts.target_xid,
        "target_name": target_name,
        "page": opts.page,
        "page_size": page_size,
        "has_prev": opts.page > 0,
        "has_next": has_next,
        "prev_page": f"{request.path}{prev_qs}",
        "next_page": f"{request.path}{next_qs}",
        "export_url": f"{request.path}/export.csv{export_qs}",
        "filters": opts.raw_filters,
        "sort_by": opts.filters.sort_by,
        "sort_dir": opts.filters.sort_dir,
        "sort_choices": sort_choices(kind),
        "format_choices": format_choices(),
        "bracket_choices": bracket_choices(),
        "service_choices": service_choices(),
        "seat_choices": SEAT_CHOICES,
        "channel": channel,
        "channel_help": web_editable_docs(Channel),
        "is_logged_in": is_logged_in,
        "is_moderator": is_moderator,
        "is_own_profile": is_own_profile,
        "blocked_users": blocked_users,
        "block_error": BLOCK_ERRORS.get(request.query.get("block_error", "")),
        "login_url": login_url(request),
    }
    return aiohttp_jinja2.render_template(path, request, context)


@routes.get(r"/g/{guild}/c/{channel}")
@web_endpoint("channel_record")
async def channel_endpoint(request: web.Request) -> web.StreamResponse:
    return await impl(request, RecordKind.CHANNEL)


@routes.get(r"/u/{user}")
@web_endpoint("user_record")
async def user_endpoint(request: web.Request) -> web.StreamResponse:
    return await impl(request, RecordKind.USER)


async def viewer_owns_profile(request: web.Request, user_xid: int) -> bool:
    """Return True when the request's logged-in viewer is the owner of `user_xid`'s profile."""
    viewer_xid, _ = await get_viewer(request)
    return viewer_xid is not None and viewer_xid == user_xid


# Block-list validation errors are surfaced to the user via a `block_error` query parameter on a
# redirect back to their profile. To avoid reflecting attacker-controlled text into the URL (and
# the page), the redirect only ever carries one of these fixed *codes*; the page maps the code to
# a server-controlled message and ignores anything not in this allow-list.
BLOCK_ERRORS = {
    "invalid": "Enter a Discord user ID or name to block.",
    "not_found": "No SpellBot user with that ID or name was found.",
    "self": "You can't block yourself.",
    "limit": (
        f"You can block at most {settings.MAX_BLOCKED_USERS} users. Unblock someone to make room."
    ),
}


async def resolve_block_target(raw: str) -> tuple[int | None, str | None]:
    """
    Resolve a block-target form value (a Discord id or name) to `(xid, None)`/`(None, code)`.

    Only existing SpellBot users can be blocked, so the form can't be used to create user rows
    for arbitrary ids.
    """
    token = (raw or "").strip().lstrip("@")
    if not token:
        return None, "invalid"
    if token.isascii() and token.isdigit():
        try:
            xid = parse_id(token, User.xid)
        except ValueError:
            return None, "not_found"
        if await services.users.get(xid) is None:
            return None, "not_found"
        return xid, None
    xid = await services.users.get_xid_by_name(token)
    if xid is None:
        return None, "not_found"
    return xid, None


def block_error_redirect(user_xid: int, code: str) -> web.Response:
    """
    Redirect back to the profile page flagging a block validation error by code.

    The destination is always this user's own internal page: `user_xid` is coerced to an int so the
    path is fixed and can never point off-site, and only a known `BLOCK_ERRORS` code is placed in
    the URL, never user-supplied text.
    """
    safe_code = code if code in BLOCK_ERRORS else "invalid"
    return redirect(f"/u/{int(user_xid)}?{urlencode({'block_error': safe_code})}")


@routes.post(r"/u/{user}/blocks/add")
@web_endpoint("user_block_add")
async def user_block_add_endpoint(request: web.Request) -> web.Response:
    """Owner-only: add a user to the profile owner's block list, then redirect back."""
    try:
        user_xid = route_id(request, "user")
    except ValueError:
        return web.Response(status=404)
    if not await viewer_owns_profile(request, user_xid):
        return web.Response(status=403, text="Forbidden")
    form = await request.post()
    target_xid, error = await resolve_block_target(str(form.get("target") or ""))
    if target_xid is None:
        assert error is not None
        return block_error_redirect(user_xid, error)
    if target_xid == user_xid:
        return block_error_redirect(user_xid, "self")
    # The viewer's own id came from Discord sign-in, so it's safe to create their row.
    await services.users.ensure_exists(user_xid)
    if not await services.users.block(user_xid, target_xid):
        return block_error_redirect(user_xid, "limit")
    return redirect(f"/u/{user_xid}")


@routes.post(r"/u/{user}/blocks/{target}/remove")
@web_endpoint("user_block_remove")
async def user_block_remove_endpoint(request: web.Request) -> web.Response:
    """Owner-only: remove a user from the profile owner's block list, then redirect back."""
    try:
        user_xid = route_id(request, "user")
        target_xid = route_id(request, "target")
    except ValueError:
        return web.Response(status=404)
    if not await viewer_owns_profile(request, user_xid):
        return web.Response(status=403, text="Forbidden")
    await services.users.unblock(user_xid, target_xid)
    return redirect(f"/u/{user_xid}")


async def viewer_can_view_game_links(
    game: dict[str, Any],
    viewer_xid: int | None,
) -> bool:
    """
    Return True when the viewer may see a game's join links on its detail page.

    Links are public when the guild has `show_links` enabled (the bot already posts
    them in the channel for everyone to see). Otherwise the links are restricted to
    the game's own players, the guild's moderators/admins, and the bot owner (the
    last two are both covered by `viewer_is_moderator`).
    """
    if game["guild"].get("show_links"):
        return True
    if viewer_xid is None:
        return False
    if any(play["user_xid"] == viewer_xid for play in game["plays"]):
        return True
    return await viewer_is_moderator(viewer_xid, game["guild"]["xid"])


@routes.get(r"/game/{game_id}")
@web_endpoint("game_detail")
async def game_endpoint(request: web.Request) -> web.Response:
    try:
        game_id = route_id(request, "game_id")
    except ValueError:
        return web.Response(status=404)
    game = await services.games.game_detail_view(game_id)
    if game is None:
        return web.Response(status=404)

    tz_offset, tz_name = viewer_timezone(request)

    viewer_xid, _ = await get_viewer(request)
    context = {
        "game": game,
        "tz_offset": tz_offset,
        "tz_name": tz_name,
        "viewer_xid": viewer_xid,
        "can_view_links": await viewer_can_view_game_links(game, viewer_xid),
    }
    return aiohttp_jinja2.render_template("game.html.j2", request, context)


@routes.get(r"/g/{guild}")
@web_endpoint("guild_detail")
async def guild_endpoint(request: web.Request) -> web.Response:
    try:
        guild_xid = route_id(request, "guild")
    except ValueError:
        return web.Response(status=404)
    guild = await services.games.guild_detail_view(guild_xid)
    if guild is None:
        return web.Response(status=404)

    tz_offset, tz_name = viewer_timezone(request)

    is_logged_in, is_moderator = await viewer_access(request, guild_xid)
    guild_settings = await services.guilds.get(guild_xid) if is_moderator else None
    awards = await services.guilds.award_list(guild_xid) if is_moderator else []
    viewer_xid, _ = await get_viewer(request)

    context = {
        "guild": guild["guild"],
        "channels": guild["channels"],
        "tz_offset": tz_offset,
        "tz_name": tz_name,
        "viewer_xid": viewer_xid,
        "is_owner": await is_owner_request(request),
        "is_logged_in": is_logged_in,
        "is_moderator": is_moderator,
        "login_url": login_url(request),
        "guild_settings": guild_settings,
        "guild_help": web_editable_docs(Guild),
        "awards": awards,
    }
    return aiohttp_jinja2.render_template("guild.html.j2", request, context)


@routes.get(r"/g/{guild}/awards")
@web_endpoint("guild_awards")
async def guild_awards_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: render the dedicated player awards management page."""
    try:
        guild_xid = route_id(request, "guild")
    except ValueError:
        return web.Response(status=404)
    guild = await services.games.guild_detail_view(guild_xid)
    if guild is None:
        return web.Response(status=404)

    if denied := await require_moderator_page(request, guild_xid):
        return denied

    viewer_xid, _ = await get_viewer(request)
    context = {
        "guild": guild["guild"],
        "viewer_xid": viewer_xid,
        "awards": await services.guilds.award_list(guild_xid),
        "award_help": award_help(),
        "award_role_max": AWARD_ROLE_MAX,
        "award_message_max": AWARD_MESSAGE_MAX,
        "award_error": AWARD_ERRORS.get(request.query.get("award_error", "")),
    }
    return aiohttp_jinja2.render_template("awards.html.j2", request, context)


@routes.post(r"/g/{guild}/promote")
@web_endpoint("guild_promote")
async def guild_promote_endpoint(request: web.Request) -> web.Response:
    """Owner-only: set a guild's `promote` flag, then redirect back to its page."""
    if not await is_owner_request(request):
        return web.Response(status=403, text="Forbidden")
    try:
        guild_xid = route_id(request, "guild")
    except ValueError:
        return web.Response(status=404)
    form = await request.post()
    promote = form.get("promote") == "true"
    await services.guilds.set_promote(guild_xid, promote)
    return redirect(f"/g/{guild_xid}")


@routes.post(r"/g/{guild}/settings")
@web_endpoint("guild_settings")
async def guild_settings_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: update a guild's settings, then redirect back to its page."""
    ids = await moderated_route(request)
    if isinstance(ids, web.Response):
        return ids
    (guild_xid,) = ids
    form = await request.post()
    viewer_xid, viewer_name = await get_viewer(request)
    with audit.actor(viewer_xid, viewer_name, audit.SOURCE_WEB):
        await services.guilds.update_settings(guild_xid, **parse_guild_settings(form))
    return redirect(f"/g/{guild_xid}")


def award_error_redirect(guild_xid: int, code: str) -> web.Response:
    """
    Redirect back to the guild page flagging an award validation error by code.

    The destination is always this guild's own internal page: `guild_xid` is coerced to an int so
    the path is fixed and can never point off-site, and `code` must be a key of `AWARD_ERRORS`, so
    no user-supplied text is ever reflected. An unrecognized code is dropped rather than reflected.
    """
    location = f"/g/{int(guild_xid)}/awards"
    if code in AWARD_ERRORS:
        location = f"{location}?{urlencode({'award_error': code})}"
    return redirect(location)


@routes.post(r"/g/{guild}/awards/add")
@web_endpoint("award_add")
async def award_add_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: create a new award on the guild, then redirect back to its page."""
    ids = await moderated_route(request)
    if isinstance(ids, web.Response):
        return ids
    (guild_xid,) = ids
    form = await request.post()
    values, error = parse_award_form(form)
    if values is None:
        assert error is not None
        return award_error_redirect(guild_xid, error)
    if await award_role_is_privileged(guild_xid, values["role"]):
        return award_error_redirect(guild_xid, "privileged_role")
    await services.guilds.award_add(
        guild_xid,
        values["count"],
        values["role"],
        values["message"],
        repeating=values["repeating"],
        remove=values["remove"],
    )
    return redirect(f"/g/{guild_xid}/awards")


@routes.post(r"/g/{guild}/awards/{award}/update")
@web_endpoint("award_update")
async def award_update_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: update one of the guild's awards, then redirect back to its page."""
    ids = await moderated_route(request, "award")
    if isinstance(ids, web.Response):
        return ids
    guild_xid, award_id = ids
    form = await request.post()
    values, error = parse_award_form(form)
    if values is None:
        assert error is not None
        return award_error_redirect(guild_xid, error)
    if await award_role_is_privileged(guild_xid, values["role"]):
        return award_error_redirect(guild_xid, "privileged_role")
    updated = await services.guilds.award_update(
        guild_xid,
        award_id,
        values["count"],
        values["role"],
        values["message"],
        repeating=values["repeating"],
        remove=values["remove"],
    )
    if updated is None:
        return web.Response(status=404)
    return redirect(f"/g/{guild_xid}/awards")


@routes.post(r"/g/{guild}/awards/{award}/delete")
@web_endpoint("award_delete")
async def award_delete_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: delete one of the guild's awards, then redirect back to its page."""
    ids = await moderated_route(request, "award")
    if isinstance(ids, web.Response):
        return ids
    guild_xid, award_id = ids
    if not await services.guilds.award_delete(guild_xid, award_id):
        return web.Response(status=404)
    return redirect(f"/g/{guild_xid}/awards")


@routes.post(r"/g/{guild}/c/{channel}/settings")
@web_endpoint("channel_settings")
async def channel_settings_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: update a channel's settings, then redirect back to its page."""
    ids = await moderated_channel_route(request)
    if isinstance(ids, web.Response):
        return ids
    guild_xid, channel_xid = ids
    form = await request.post()
    viewer_xid, viewer_name = await get_viewer(request)
    with audit.actor(viewer_xid, viewer_name, audit.SOURCE_WEB):
        await services.channels.update_settings(
            guild_xid,
            channel_xid,
            **parse_channel_settings(form),
        )
    return redirect(f"/g/{guild_xid}/c/{channel_xid}")


@routes.post(r"/g/{guild}/c/{channel}/forget")
@web_endpoint("channel_forget")
async def channel_forget_endpoint(request: web.Request) -> web.Response:
    """Moderator-only: forget (delete) a channel's settings, then redirect to its guild page."""
    ids = await moderated_channel_route(request)
    if isinstance(ids, web.Response):
        return ids
    guild_xid, channel_xid = ids
    viewer_xid, viewer_name = await get_viewer(request)
    with audit.actor(viewer_xid, viewer_name, audit.SOURCE_WEB):
        await services.channels.forget(guild_xid, channel_xid)
    return redirect(f"/g/{guild_xid}")


# A cell starting with one of these is run as a formula by Excel, Sheets, and LibreOffice.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_cell(value: Any) -> Any:
    """
    Make a CSV cell safe to open in a spreadsheet.

    Names in exports come from Discord, so anyone can pick one like `=HYPERLINK(...)` and
    have it run when a moderator opens the file. A leading `'` makes the spreadsheet show
    the text as-is (the OWASP recommendation for CSV injection).
    """
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def csv_line(values: list[Any]) -> bytes:
    """Serialize a single CSV row to UTF-8 bytes, neutralizing spreadsheet formulas."""
    buf = io.StringIO()
    csv.writer(buf).writerow([csv_cell(value) for value in values])
    return buf.getvalue().encode("utf-8")


def iso_utc(updated_at_ms: float) -> str:
    """Format a millis-since-epoch float as an ISO-8601 UTC timestamp."""
    return datetime.fromtimestamp(updated_at_ms / 1000, tz=UTC).isoformat()


def format_user_export_row(record: dict[str, Any], *, include_link: bool) -> list[Any]:
    """Build the per-game CSV row for a user export, leaving out the link unless allowed."""
    players = "; ".join(f"{name} ({data[0]})" for name, data in record["scores"].items())
    return [
        record["id"],
        iso_utc(record["updated_at"]),
        record["guild_name"],
        record["channel_name"],
        record["format"],
        record["seats"],
        record["bracket"],
        record["locale"],
        (record["link"] or "") if include_link else "",
        players,
    ]


def format_channel_export_row(record: dict[str, Any], *, include_link: bool) -> list[Any]:
    """Build the per-player CSV row for a channel export, leaving out the link unless allowed."""
    return [
        record["id"],
        iso_utc(record["updated_at"]),
        record["guild_name"],
        record["channel_name"],
        record["format"],
        record["seats"],
        record["bracket"],
        record["locale"],
        (record["link"] or "") if include_link else "",
        record["user_name"] or "",
        record["user_xid"],
    ]


async def channel_export_includes_links(request: web.Request, guild_xid: int) -> bool:
    """
    Whether a channel export may include game join links for the requesting viewer.

    This is the game page's rule (see `viewer_can_view_game_links`) applied to the whole
    guild: links are public when the guild posts them in its channels, and otherwise only
    its moderators see them. Players get their own games' links from their user export.
    """
    guild = await services.guilds.get(guild_xid)
    if guild is not None and guild.show_links:
        return True
    return await request_is_moderator(request, guild_xid)


async def fetch_export(request: web.Request, kind: RecordKind) -> tuple[str, list[bytes]] | None:
    """Fetch the export's filename and encoded CSV chunks, or None if there's no such export."""
    try:
        if kind is RecordKind.CHANNEL:
            guild_xid = route_id(request, "guild")
            target_xid = route_id(request, "channel")
        else:
            target_xid = route_id(request, "user")
    except ValueError:
        return None

    if kind is RecordKind.CHANNEL:
        if not await services.plays.channel_export_target_exists(guild_xid, target_xid):
            return None
        header = CHANNEL_EXPORT_HEADER
        stream = services.plays.stream_channel_records(guild_xid, target_xid)
        format_row = format_channel_export_row
        include_link = await channel_export_includes_links(request, guild_xid)
        filename_part = f"channel-{target_xid}"
    else:
        if not await services.plays.user_export_target_exists(target_xid):
            return None
        header = USER_EXPORT_HEADER
        stream = services.plays.stream_user_records(target_xid)
        format_row = format_user_export_row
        # As on the profile page, only the player themselves sees their games' links.
        include_link = await viewer_owns_profile(request, target_xid)
        filename_part = f"user-{target_xid}"

    chunks = [csv_line(header)]
    lines: list[bytes] = []
    async with aclosing(stream) as records:
        async for record in records:
            lines.append(csv_line(format_row(record, include_link=include_link)))
            if len(lines) == EXPORT_CHUNK_LINES:
                chunks.append(b"".join(lines))
                lines.clear()
    if lines:
        chunks.append(b"".join(lines))
    today = datetime.now(tz=UTC).strftime("%Y%m%d")
    return f"spellbot-{filename_part}-{today}.csv", chunks


def export_page_path(request: web.Request) -> str:
    """Return the path of the record page that links to the requested export."""
    return request.rel_url.raw_path.removesuffix("/export.csv")


def came_from_our_site(request: web.Request) -> bool:
    """
    Whether an export was requested by following the link on its record page.

    Browsers say so in `Sec-Fetch-Site`. Ones too old to send it must name the record page as
    the `Referer`. Both can be faked, so this only stops scrapers that don't bother.
    """
    site = request.headers.get("Sec-Fetch-Site")
    if site is not None:
        return site == "same-origin"
    try:
        referer = urlsplit(request.headers.get("Referer", ""))
    except ValueError:
        return False
    return referer.netloc == request.host and referer.path == export_page_path(request)


def exports_busy() -> web.Response:
    """Build the 503 response for an export turned away because too many are running."""
    return web.Response(
        status=503,
        text="Too many exports in progress, please try again shortly",
        headers={"Retry-After": str(EXPORT_BUSY_RETRY_AFTER_S)},
    )


async def export_impl(request: web.Request, kind: RecordKind) -> web.StreamResponse:
    if is_crawler(request):
        return web.Response(status=403, text="Forbidden")
    if not came_from_our_site(request):
        # Someone with a bookmarked or shared link can still export from the page itself.
        query = request.rel_url.raw_query_string
        return redirect(export_page_path(request) + (f"?{query}" if query else ""))
    if await rate_limited(request, f"export:{request.remote}", limit=EXPORT_RATE_LIMIT):
        return too_many_requests()
    if export_slots.locked():
        return exports_busy()

    async with export_slots:
        if kind is RecordKind.CHANNEL:
            async with shared_slot(
                "channel_export",
                slots=CHANNEL_EXPORT_SLOTS,
                ttl_s=CHANNEL_EXPORT_SLOT_TTL_S,
            ) as claimed:
                if not claimed:
                    return exports_busy()
                export = await fetch_export(request, kind)
        else:
            export = await fetch_export(request, kind)
        # The whole export is in memory now, so hand the connection back before sending
        # it; otherwise a client reading slowly would hold it for the entire download.
        await release_connection()
    if export is None:
        return web.Response(status=404)
    filename, chunks = export

    response = web.StreamResponse(
        status=200,
        headers={
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
    response.set_cookie(
        EXPORT_STARTED_COOKIE,
        "1",
        max_age=EXPORT_STARTED_COOKIE_MAX_AGE_S,
        samesite="Lax",
    )
    response.enable_compression(force=web.ContentCoding.gzip)
    response.enable_chunked_encoding()

    try:
        await response.prepare(request)
        for chunk in chunks:
            await response.write(chunk)
        # No `write_eof()` here: aiohttp finishes the response after the handler returns, and
        # quietly handles a client that's gone by then. Finishing it here too would flush the
        # gzip stream twice when the client drops at the end (`zlib.error`).
    except ConnectionResetError, ConnectionError:
        # The client disconnected mid-export (closed the tab, timed out, etc.).
        # Nothing left to send, and it's not an error on our side.
        logger.info("client disconnected during %s export", kind.name.lower())
    return response


@routes.get(r"/g/{guild}/c/{channel}/export.csv")
@web_endpoint("channel_record_export")
async def channel_export_endpoint(request: web.Request) -> web.StreamResponse:
    return await export_impl(request, RecordKind.CHANNEL)


@routes.get(r"/u/{user}/export.csv")
@web_endpoint("user_record_export")
async def user_export_endpoint(request: web.Request) -> web.StreamResponse:
    return await export_impl(request, RecordKind.USER)
