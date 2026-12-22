# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import aiohttp_jinja2
from aiohttp import web
from aiohttp_session import get_session
from ddtrace.trace import tracer

from spellbot import services
from spellbot.database import db_session_manager, statement_timeout
from spellbot.services.filters import parse_guild, parse_period
from spellbot.web.api.admin_auth import is_owner_session
from spellbot.web.tools import tag_web_request

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Coroutine

    from spellbot.data import TokenData
    from spellbot.services.filters import GuildFilter, PeriodSpec

routes = web.RouteTableDef()


@routes.get("/admin/dashboard")
@tracer.wrap(name="web", resource="dashboard")
async def dashboard_endpoint(request: web.Request) -> web.Response:
    """Render the dashboard shell page. Panels are populated by dashboard.js."""
    tag_web_request(request)
    session = await get_session(request)
    admin_name = session.get("name") or "admin"
    context = {"admin_name": admin_name, "is_owner": is_owner_session(session)}
    return aiohttp_jinja2.render_template("dashboard.html.j2", request, context)


@routes.post("/admin/dashboard/sql")
@tracer.wrap(name="web", resource="dashboard_sql")
async def dashboard_sql_endpoint(request: web.Request) -> web.Response:
    """Run an owner-only, read-only ad-hoc SQL query and return the rows as JSON."""
    tag_web_request(request)
    payload = await owner_json_body(request)
    if isinstance(payload, web.Response):
        return payload
    query = payload.get("query")
    if not isinstance(query, str):
        return web.json_response({"error": "Missing 'query' string."}, status=400)
    # `dashboard_run_sql` opens its own connection as the console's SELECT-only role, so
    # no surrounding `db_session_manager()` is needed here.
    data = await services.dashboard.dashboard_run_sql(query)
    return web.json_response(data, status=400 if "error" in data else 200)


# A new key is shown exactly once, so make sure no cache keeps a copy of the response.
NO_STORE = {"Cache-Control": "no-store"}


def token_json(token: TokenData) -> dict[str, Any]:
    """Describe a token for the dashboard. The key hash is never sent to the browser."""
    return {
        "id": token.id,
        "created_on": token.created_at.date().isoformat(),
        "scopes": token.scopes,
        "note": token.note,
    }


async def owner_json_body(request: web.Request) -> dict[str, Any] | web.Response:
    """
    Return the JSON object body of an owner's request, or the error response to send.

    Requiring a JSON content type means a plain HTML form on another site can't post
    here, on top of the `SameSite=Lax` session cookie.
    """
    if not is_owner_session(await get_session(request)):
        return web.json_response({"error": "Forbidden"}, status=403)
    if request.content_type != "application/json":
        return web.json_response({"error": "Expected a JSON body."}, status=415)
    try:
        payload = await request.json()
    except ValueError:  # includes json.JSONDecodeError
        return web.json_response({"error": "Invalid JSON body."}, status=400)
    if not isinstance(payload, dict):
        return web.json_response({"error": "Expected a JSON object."}, status=400)
    return payload


@routes.get("/admin/dashboard/tokens")
@tracer.wrap(name="web", resource="dashboard_tokens")
async def dashboard_tokens_endpoint(request: web.Request) -> web.Response:
    """List the active API tokens (owner only)."""
    tag_web_request(request)
    if not is_owner_session(await get_session(request)):
        return web.json_response({"error": "Forbidden"}, status=403)
    async with db_session_manager():
        tokens = await services.apps.list_tokens()
    return web.json_response({"tokens": [token_json(token) for token in tokens]})


@routes.post("/admin/dashboard/tokens")
@tracer.wrap(name="web", resource="dashboard_token_create")
async def dashboard_token_create_endpoint(request: web.Request) -> web.Response:
    """Create an API token (owner only) and return its key, which is shown only this once."""
    tag_web_request(request)
    payload = await owner_json_body(request)
    if isinstance(payload, web.Response):
        return payload
    raw_scopes, note = payload.get("scopes"), payload.get("note")
    scopes = services.apps.parse_scopes(raw_scopes) if isinstance(raw_scopes, str) else None
    if scopes is None:
        return web.json_response({"error": "Enter at least one scope."}, status=400)
    note = (note.strip() or None) if isinstance(note, str) else None
    async with db_session_manager():
        token, key = await services.apps.create_token(scopes=scopes, note=note)
    return web.json_response({"token": token_json(token), "key": key}, headers=NO_STORE)


@routes.post("/admin/dashboard/tokens/revoke")
@tracer.wrap(name="web", resource="dashboard_token_revoke")
async def dashboard_token_revoke_endpoint(request: web.Request) -> web.Response:
    """Revoke an API token (owner only)."""
    tag_web_request(request)
    payload = await owner_json_body(request)
    if isinstance(payload, web.Response):
        return payload
    token_id = payload.get("id")
    if not isinstance(token_id, int) or isinstance(token_id, bool):
        return web.json_response({"error": "Missing token 'id'."}, status=400)
    async with db_session_manager():
        revoked = await services.apps.revoke_token(token_id)
    if not revoked:
        return web.json_response({"error": f"No active token with id {token_id}."}, status=404)
    return web.json_response({"revoked": token_id})


def dashboard_query(request: web.Request) -> tuple[PeriodSpec, GuildFilter]:
    """Parse the shared `period` and `guild` query parameters."""
    return parse_period(request.query.get("period")), parse_guild(request.query.get("guild"))


type PanelFetch = Callable[[PeriodSpec, GuildFilter], Awaitable[dict[str, Any]]]
type PanelKey = tuple[str, str, str, int | None]

# A dashboard load fires one request per panel, and some panels scan whole tables. Each
# process runs only this many panels at once; the rest wait their turn. Without the cap, a
# few filter changes in a row ran over a hundred of these queries together, pinned the
# database's CPU, and used up the API's whole pool of
# `DATABASE_POOL_SIZE + DATABASE_POOL_MAX_OVERFLOW` connections.
DASHBOARD_PANEL_SLOTS = 4
dashboard_slots = asyncio.Semaphore(DASHBOARD_PANEL_SLOTS)

# The load balancer gives up on a request after 60 seconds idle, so work past that is
# wasted: Postgres cancels any one panel statement that runs longer than this.
DASHBOARD_STATEMENT_TIMEOUT_MS = 50_000

# How long a finished panel is served from memory before it is fetched again. Real-time
# gauges are never kept, but identical requests made while one is running still share it.
DASHBOARD_PANEL_TTL_S = 300.0
LIVE_PANELS = frozenset({"dashboard_queue_depth", "dashboard_active_queues"})


@dataclass
class CachedPanel:
    """A panel fetch shared by every request for the same panel, period and guild filter."""

    task: asyncio.Task[dict[str, Any]]
    ttl_s: float
    done_at: float | None = None

    def is_live(self, now: float) -> bool:
        """Whether this fetch is still running, or finished recently enough to reuse."""
        if not self.task.done():
            return True
        return self.done_at is not None and now - self.done_at < self.ttl_s


class PanelCache:
    """
    Per-process store of panel fetches, so repeat loads don't run the same queries again.

    A fetch that fails is dropped as soon as it ends, so the next request tries again.
    Requests already waiting on it all get its error.
    """

    def __init__(self) -> None:
        self.entries: dict[PanelKey, CachedPanel] = {}

    def get(self, key: PanelKey) -> asyncio.Task[dict[str, Any]] | None:
        """Return the fetch for `key` if it is running or still fresh."""
        entry = self.entries.get(key)
        return entry.task if entry and entry.is_live(time.monotonic()) else None

    def start(
        self,
        key: PanelKey,
        fetch: Coroutine[Any, Any, dict[str, Any]],
        ttl_s: float,
    ) -> asyncio.Task[dict[str, Any]]:
        """Run `fetch` as the shared fetch for `key`, dropping any entries gone stale."""
        now = time.monotonic()
        self.entries = {k: v for k, v in self.entries.items() if v.is_live(now)}
        entry = CachedPanel(task=asyncio.create_task(fetch), ttl_s=ttl_s)
        self.entries[key] = entry

        def finished(task: asyncio.Task[dict[str, Any]]) -> None:
            # A running entry is never replaced, so on failure `key` still holds this one.
            if task.cancelled() or task.exception() is not None:
                self.entries.pop(key, None)
                return
            entry.done_at = time.monotonic()

        entry.task.add_done_callback(finished)
        return entry.task

    def clear(self) -> None:
        self.entries.clear()


panel_cache = PanelCache()


def client_gone(request: web.Request) -> bool:
    """Whether the client hung up, as the dashboard does on requests a filter change outdated."""
    transport = request.transport
    return transport is None or transport.is_closing()


async def fetch_panel(
    fetch_fn: PanelFetch,
    period: PeriodSpec,
    opts: GuildFilter,
) -> dict[str, Any]:
    """Run `fetch_fn` inside a DB session whose statements are cut off at the time limit."""
    async with db_session_manager(), statement_timeout(DASHBOARD_STATEMENT_TIMEOUT_MS):
        return await fetch_fn(period, opts)


async def load_panel(request: web.Request, name: str) -> dict[str, Any] | None:
    """
    Return the data for the panel `services.dashboard.<name>` serves.

    A fetch another request started for the same panel, period and guild filter is reused
    while it runs and, unless the panel is live, for `DASHBOARD_PANEL_TTL_S` after.

    Returns `None`, having run nothing, if the client hung up while it waited for a slot.
    The shared fetch is shielded, so one client hanging up never cancels it for the rest.
    """
    period, opts = dashboard_query(request)
    key: PanelKey = (name, period.period, opts.mode, opts.xid)
    if (task := panel_cache.get(key)) is None:
        async with dashboard_slots:
            # Another request may have started this panel while this one waited.
            if (task := panel_cache.get(key)) is None:
                if client_gone(request):
                    return None
                fetch_fn: PanelFetch = getattr(services.dashboard, name)
                ttl_s = 0.0 if name in LIVE_PANELS else DASHBOARD_PANEL_TTL_S
                task = panel_cache.start(key, fetch_panel(fetch_fn, period, opts), ttl_s)
                return await asyncio.shield(task)
    return await asyncio.shield(task)


async def dashboard_json_endpoint(request: web.Request, name: str) -> web.Response:
    """Return the data for the panel `services.dashboard.<name>` serves, as JSON."""
    data = await load_panel(request, name)
    if data is None:
        # Nobody is listening for this, but answer with something.
        return web.json_response({"error": "Client closed the request."}, status=499)
    return web.json_response(data)


# Panels served as JSON straight from a `services.dashboard` function. The slug `x-y` is served
# at `/admin/dashboard/x-y` by `dashboard_x_y`, and traced as the `dashboard_x_y` resource.
JSON_PANELS = (
    "summary",
    "totals",
    "users-activity",
    "games",
    "casual-vs-cedh",
    "server-popularity",
    "service-popularity",
    "bracket-adoption",
    "user-languages",
    "game-languages",
    "top-guild-per-service",
    "top-guild-per-game-language",
    "guild-languages",
    "hour-of-day",
    "day-of-week",
    "popular-formats",
    "popular-seats",
    "top-players",
    "top-blocked",
    "avg-wait-time",
    "games-per-player",
    "rules",
    "cohort-retention",
    "activity-heatmap",
    "wait-time-distribution",
    "voice-adoption",
    "blind-adoption",
    "to-mode-adoption",
    "competitive-adoption",
    "playgroup-adoption",
    "castlog-adoption",
    "war-usage",
    "mythic-verification",
    "queue-depth",
    "active-queues",
)


def add_json_panel(slug: str) -> None:
    """Serve the JSON panel `slug`, looking its service function up on each request."""
    name = f"dashboard_{slug.replace('-', '_')}"

    async def endpoint(request: web.Request) -> web.Response:
        tag_web_request(request)
        return await dashboard_json_endpoint(request, name)

    endpoint.__name__ = f"{name}_endpoint"
    routes.get(f"/admin/dashboard/{slug}")(tracer.wrap(name="web", resource=name)(endpoint))


for json_panel in JSON_PANELS:
    add_json_panel(json_panel)


@routes.get("/admin/dashboard/guilds")
@tracer.wrap(name="web", resource="dashboard_guilds")
async def dashboard_guilds_endpoint(request: web.Request) -> web.Response:
    """Return all known guilds for the dashboard's filter dropdown."""
    tag_web_request(request)
    del request
    async with db_session_manager():
        return web.json_response({"guilds": await services.dashboard.dashboard_guilds()})
