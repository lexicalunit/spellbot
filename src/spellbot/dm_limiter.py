# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import logging
import secrets
import time
from typing import TYPE_CHECKING, Literal, cast

from spellbot.redis_client import get_redis
from spellbot.settings import settings

if TYPE_CHECKING:
    from collections.abc import Awaitable

logger = logging.getLogger(__name__)

DMKind = Literal["start", "notification"]

DM_WINDOW_KEY_PREFIX = "dm:window:"


def window_key_for(kind: DMKind) -> str:
    return f"{DM_WINDOW_KEY_PREFIX}{kind}"


def user_window_key(user_xid: int) -> str:
    """Return the window that counts one person's notification DMs."""
    return f"{DM_WINDOW_KEY_PREFIX}notification:user:{user_xid}"


# Atomic sliding-window check-and-record across one or more windows. ARGV[1] is the window in
# seconds, ARGV[2] the current time, ARGV[3] a unique member, and ARGV[3 + i] the threshold for
# KEYS[i]. Trims entries older than the window from every key, and returns 0 without recording
# anything if any key is at its threshold. Otherwise records the member in every key and
# returns 1, so a DM always counts against all of its windows or none of them.
DM_LIMIT_SCRIPT = """
local window = tonumber(ARGV[1])
local now = tonumber(ARGV[2])
local member = ARGV[3]
local cutoff = now - window
for i, key in ipairs(KEYS) do
  redis.call("ZREMRANGEBYSCORE", key, "-inf", cutoff)
  if redis.call("ZCARD", key) >= tonumber(ARGV[3 + i]) then
    return 0
  end
end
for _, key in ipairs(KEYS) do
  redis.call("ZADD", key, now, member)
  redis.call("EXPIRE", key, window)
end
return 1
"""


def threshold_for(kind: DMKind) -> int:
    if kind == "notification":
        return settings.DM_NOTIFICATION_BUDGET
    return settings.DM_WINDOW_LIMIT


async def try_consume_dm_slot(kind: DMKind, user_xid: int | None = None) -> bool:
    """
    Reserve a DM slot in the sliding window for the given priority.

    Returns True if the DM may proceed. "start" DMs are always allowed and
    bypass the rate limiter entirely since they are user-critical. For
    "notification" the limiter is fail-closed so a Redis outage cannot
    trigger a flood. A notification to a known `user_xid` also counts against
    that person's own window (`DM_NOTIFICATION_PER_USER`), so one recipient
    can't take the whole bot-wide budget.
    """
    if kind == "start":
        return True

    if not settings.REDIS_URL:
        return False

    threshold = threshold_for(kind)
    if threshold <= 0:
        return False

    windows = [(window_key_for(kind), threshold)]
    if user_xid is not None:
        windows.append((user_window_key(user_xid), settings.DM_NOTIFICATION_PER_USER))
    keys = [key for key, _ in windows]
    thresholds = [str(limit) for _, limit in windows]

    member = f"{time.time_ns()}:{secrets.token_hex(4)}"
    try:
        redis = await get_redis()
        result = await cast(
            "Awaitable[int]",
            redis.eval(
                DM_LIMIT_SCRIPT,
                len(keys),
                *keys,
                str(settings.DM_WINDOW_SECONDS),
                str(int(time.time())),
                member,
                *thresholds,
            ),
        )
    except Exception:
        logger.warning("redis error in dm rate limiter", exc_info=True)
        return False
    return int(result) == 1
