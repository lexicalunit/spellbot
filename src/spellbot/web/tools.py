# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import functools
import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, cast
from uuid import uuid4

from aiohttp import web
from crawlerdetect import CrawlerDetect
from ddtrace.trace import tracer

from spellbot.database import db_session_manager
from spellbot.metrics import add_span_request_id, generate_request_id, tag_span
from spellbot.models import Channel, Game, Guild, GuildAward, User, column_max
from spellbot.redis_client import get_redis
from spellbot.settings import settings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from sqlalchemy.orm import QueryableAttribute

logger = logging.getLogger(__name__)

RATE_LIMIT = 10  # attempts
TIME_WINDOW = 60  # seconds
RATE_LIMIT_SCRIPT = """
local current
current = redis.call("INCR", KEYS[1])
if tonumber(current) == 1 then
  redis.call("EXPIRE", KEYS[1], ARGV[1])
end
return current
"""

# Shared across requests: `is_crawler` doesn't await between matching and returning,
# so the detector's per-call match state can't interleave between requests.
crawler_detect = CrawlerDetect()


def redirect(location: str) -> web.Response:
    """
    Build a 302 redirect response.

    Returning `web.HTTPFound` is deprecated by aiohttp and raising it would skip
    the middlewares, so return a plain response instead.
    """
    return web.Response(status=302, headers={"Location": location})


def tag_web_request(request: web.Request) -> None:
    """
    Tag the current web span with a fresh request id and the client's IP.

    Behind the load balancer `request.remote` is the forwarded client address (see
    `forwarded_ip_middleware`), which is also what the rate limiter keys on.
    """
    add_span_request_id(generate_request_id())
    tag_span(client_ip=request.remote)


def parse_id(raw: str, column: QueryableAttribute[int]) -> int:
    """
    Parse `raw` as a value of the integer id `column`, raising `ValueError` if it isn't one.

    Plain `int()` also takes signs, spaces, underscores, non-ASCII digits, and numbers too
    big for the column, which the database then rejects with an error (a 500 for the
    visitor). This takes only ASCII digits that fit.
    """
    if not (raw.isascii() and raw.isdigit()):
        msg = f"not an id: {raw!r}"
        raise ValueError(msg)
    maximum = column_max(column)
    # Checking the length first also keeps `int()` from refusing a huge digit string.
    if len(raw) > len(str(maximum)) or int(raw) > maximum:
        msg = f"id out of range: {raw[:30]!r}"
        raise ValueError(msg)
    return int(raw)


# The column each id in a route's path refers to, by the name the routes give it.
ROUTE_ID_COLUMNS: dict[str, QueryableAttribute[int]] = {
    "award": GuildAward.id,
    "channel": Channel.xid,
    "game": Game.id,
    "game_id": Game.id,
    "guild": Guild.xid,
    "target": User.xid,
    "user": User.xid,
}


def route_id(request: web.Request, name: str) -> int:
    """Parse the route's `name` id (see `parse_id`), raising `ValueError` if it isn't one."""
    return parse_id(request.match_info[name], ROUTE_ID_COLUMNS[name])


# Pages past this are empty for any real history, and capping it keeps the query's
# `OFFSET` well within range.
MAX_PAGE = 1_000_000


def parse_page(raw: str | None) -> int:
    """Parse a `page` query value, using the first page for anything that isn't a number."""
    if not raw or not (raw.isascii() and raw.isdigit()):
        return 0
    # Checking the length first also keeps `int()` from refusing a huge digit string.
    if len(raw) > len(str(MAX_PAGE)):
        return MAX_PAGE
    return min(int(raw), MAX_PAGE)


def is_crawler(request: web.Request) -> bool:
    """Whether the request comes from a self-identified crawler."""
    return crawler_detect.is_crawler(request.headers.get("User-Agent", ""))


async def rate_limited(
    request: web.Request,
    key: str | None = None,
    *,
    limit: int = RATE_LIMIT,
) -> bool:
    """Count this request against `key` (default: the client IP) and report if it's over."""
    return await over_rate_limit(rate_limit_key(request, key), limit=limit)


async def already_rate_limited(
    request: web.Request,
    key: str | None = None,
    *,
    limit: int = RATE_LIMIT,
) -> bool:
    """
    Report whether `key` (default: the client IP) has used up its `limit`, without counting.

    For limits on failures only: check this before an attempt, and count the attempt with
    `rate_limited` only if it fails. Successful requests then never use up the limit.
    """
    return await at_rate_limit(rate_limit_key(request, key), limit=limit)


def rate_limit_key(request: web.Request, key: str | None) -> str:
    return key or f"rate_limit:{request.remote}"


def too_many_requests() -> web.Response:
    """Build the 429 response for a rate-limited client, saying when to try again."""
    return web.Response(
        status=429,
        text="Too many requests",
        headers={"Retry-After": str(TIME_WINDOW)},
    )


async def over_rate_limit(key: str, *, limit: int = RATE_LIMIT) -> bool:
    """
    Count one attempt against `key` and report if it's over `limit` per `TIME_WINDOW`.

    Without Redis, whether unconfigured or erroring, there's no limit: an outage
    shouldn't take the API down with it.
    """
    if not settings.REDIS_URL:
        return False

    try:
        redis = await get_redis()
        resp = await cast(
            "Awaitable[str]",
            redis.eval(RATE_LIMIT_SCRIPT, 1, key, str(TIME_WINDOW)),
        )
    except Exception:
        logger.warning("redis error in rate limiter", exc_info=True)
        return False
    return int(resp) > limit


async def at_rate_limit(key: str, *, limit: int = RATE_LIMIT) -> bool:
    """
    Report whether `key` has been counted `limit` times this `TIME_WINDOW`, without counting.

    Fails open without Redis, like `over_rate_limit`.
    """
    if not settings.REDIS_URL:
        return False

    try:
        redis = await get_redis()
        count = await redis.get(key)
    except Exception:
        logger.warning("redis error in rate limiter", exc_info=True)
        return False
    return count is not None and int(count) >= limit


# Frees a slot only if we still hold it: once it expires, someone else may have claimed it.
FREE_SLOT_SCRIPT = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
  return redis.call("DEL", KEYS[1])
end
return 0
"""


async def claim_slot(name: str, token: str, *, slots: int, ttl_s: int) -> str | None:
    """Claim one of the slots for `token` and return its key, or None if all are busy."""
    redis = await get_redis()
    for slot in range(slots):
        key = f"slot:{name}:{slot}"
        if await redis.set(key, token, nx=True, ex=ttl_s):
            return key
    return None


@asynccontextmanager
async def shared_slot(name: str, *, slots: int, ttl_s: int) -> AsyncGenerator[bool]:
    """
    Hold one of `slots` slots shared by every web process, yielding whether one was free.

    A slot frees itself after `ttl_s`, in case the process holding it is killed. Without
    Redis there's always a slot, like `over_rate_limit`.
    """
    if not settings.REDIS_URL:
        yield True
        return

    token = uuid4().hex
    try:
        key = await claim_slot(name, token, slots=slots, ttl_s=ttl_s)
    except Exception:
        logger.warning("redis error claiming a slot", exc_info=True)
        yield True
        return
    if key is None:
        yield False
        return

    try:
        yield True
    finally:
        try:
            redis = await get_redis()
            await cast("Awaitable[int]", redis.eval(FREE_SLOT_SCRIPT, 1, key, token))
        except Exception:
            logger.warning("redis error freeing a slot", exc_info=True)


type Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


# How long a client gets to send its whole request body.
REQUEST_BODY_TIMEOUT_S = 10


async def read_body(request: web.Request) -> web.Response | None:
    """
    Read the whole request body, or return the response to send if it took too long.

    Call it before any database work. A client can send its body as slowly as it likes, and a
    handler waiting on it while holding a pooled database connection lets a few slow requests
    use up the pool for everyone. aiohttp keeps the body it read, so the handler's later
    `request.post()` or `request.json()` doesn't wait on the client again.
    """
    if not request.body_exists:
        return None
    try:
        async with asyncio.timeout(REQUEST_BODY_TIMEOUT_S):
            await request.read()
    except TimeoutError:
        return web.Response(status=408, text="Request body took too long.")
    return None


def web_endpoint(resource: str) -> Callable[[Handler], Handler]:
    """
    Trace a route as the `web` span `resource`, tagged with a request id, in a DB session.

    The request body is read first (see `read_body`), so the session never waits on the client.
    """

    def decorate(handler: Handler) -> Handler:
        @functools.wraps(handler)
        async def endpoint(request: web.Request) -> web.StreamResponse:
            tag_web_request(request)
            if (too_slow := await read_body(request)) is not None:
                return too_slow
            async with db_session_manager():
                return await handler(request)

        return tracer.wrap(name="web", resource=resource)(endpoint)

    return decorate
