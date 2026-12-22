# Copyright (c) 2026 spellbot@lexicalunit.com

from __future__ import annotations

import asyncio
import json
import re
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlparse

import pytest
import pytest_asyncio
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError

from spellbot import services
from spellbot.database import DatabaseSession, db_session_manager
from spellbot.services import users
from spellbot.settings import Settings, settings
from spellbot.web.api import admin_auth
from spellbot.web.api import dashboard as dashboard_api
from tests.mocks.decoys import ANY
from tests.mocks.http import discord_oauth, serve_httpx

if TYPE_CHECKING:
    from aiohttp import web
    from aiohttp.test_utils import TestClient
    from decoy import Decoy
    from freezegun.api import FrozenDateTimeFactory

    from spellbot.services.filters import GuildFilter, PeriodSpec
    from tests.fixtures import Stub

    WebClient = TestClient[web.Request, web.Application]

pytestmark = pytest.mark.use_db


async def configure_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(admin_auth.settings, "BOT_APPLICATION_ID", "appid-1")
    monkeypatch.setattr(admin_auth.settings, "BOT_CLIENT_SECRET", "secret-1")
    # Must match the test client's host so `canonical_host_redirect` is a no-op.
    monkeypatch.setattr(admin_auth.settings, "API_BASE_URL", "http://127.0.0.1")
    monkeypatch.setattr(admin_auth.settings, "OWNER_XID", 42)


@pytest_asyncio.fixture
async def admin_client(client: WebClient, monkeypatch: pytest.MonkeyPatch) -> WebClient:
    """Return a test client whose cookie jar holds a valid admin session for xid=42."""
    await configure_admin(monkeypatch)
    login_resp = await client.get("/admin/login", allow_redirects=False)
    state = parse_qs(urlparse(login_resp.headers["Location"]).query)["state"][0]
    serve_httpx(monkeypatch, discord_oauth(identify_json={"id": "42", "username": "admin"}))
    cb = await client.get(
        f"/admin/oauth/callback?code=abc&state={state}",
        allow_redirects=False,
    )
    assert cb.status == 302
    return client


# Each tuple: (url path, expected top-level JSON key(s) that must be present).
JSON_ENDPOINTS: list[tuple[str, set[str]]] = [
    (
        "/admin/dashboard/summary",
        {
            "games",
            "expired",
            "fill_rate",
            "players",
            "servers",
            "brackets",
            "period",
            "bucket",
        },
    ),
    ("/admin/dashboard/totals", {"games", "players", "servers"}),
    ("/admin/dashboard/users-activity", {"new_users", "dau", "wau", "mau", "dau_mau"}),
    ("/admin/dashboard/games", {"started", "expired"}),
    ("/admin/dashboard/casual-vs-cedh", {"casual", "cedh"}),
    ("/admin/dashboard/server-popularity", {"series", "totals"}),
    ("/admin/dashboard/service-popularity", {"series"}),
    ("/admin/dashboard/bracket-adoption", {"rate", "leaders"}),
    ("/admin/dashboard/user-languages", {"rows"}),
    ("/admin/dashboard/game-languages", {"rows"}),
    ("/admin/dashboard/top-guild-per-game-language", {"rows"}),
    ("/admin/dashboard/guild-languages", {"rows"}),
    ("/admin/dashboard/hour-of-day", {"hours"}),
    ("/admin/dashboard/day-of-week", {"days"}),
    ("/admin/dashboard/popular-formats", {"rows"}),
    ("/admin/dashboard/popular-seats", {"rows"}),
    ("/admin/dashboard/top-players", {"rows"}),
    ("/admin/dashboard/top-blocked", {"rows"}),
    ("/admin/dashboard/avg-wait-time", {"series"}),
    ("/admin/dashboard/games-per-player", {"median", "histogram"}),
    ("/admin/dashboard/rules", {"top_rules", "rule_ngrams"}),
    ("/admin/dashboard/cohort-retention", {"cohorts", "unit", "max_offset"}),
    ("/admin/dashboard/activity-heatmap", {"cells"}),
    ("/admin/dashboard/wait-time-distribution", {"p50", "p95", "p99"}),
    ("/admin/dashboard/top-guild-per-service", {"rows"}),
    ("/admin/dashboard/voice-adoption", {"rate"}),
    ("/admin/dashboard/blind-adoption", {"rate"}),
    ("/admin/dashboard/to-mode-adoption", {"rate"}),
    ("/admin/dashboard/competitive-adoption", {"rate"}),
    ("/admin/dashboard/mythic-verification", {"rate"}),
    ("/admin/dashboard/playgroup-adoption", {"rate"}),
    ("/admin/dashboard/castlog-adoption", {"rate"}),
    ("/admin/dashboard/war-usage", {"played", "unplayed", "servers", "wars"}),
    ("/admin/dashboard/queue-depth", {"total", "by_format"}),
    ("/admin/dashboard/active-queues", {"rows"}),
    ("/admin/dashboard/guilds", {"guilds"}),
]


@pytest.mark.asyncio
class TestDashboardShell:
    async def test_shell_renders_when_authenticated(self, admin_client: WebClient) -> None:
        resp = await admin_client.get("/admin/dashboard")
        assert resp.status == 200
        body = await resp.text()
        assert "SpellBot" in body or "dashboard" in body.lower()
        scripts = re.findall(r'<script src="https://cdn[^>]*>', body)
        assert len(scripts) == 2
        assert all(
            'integrity="sha384-' in tag and 'crossorigin="anonymous"' in tag for tag in scripts
        )

    async def test_shell_redirects_when_unauthenticated(self, client: WebClient) -> None:
        resp = await client.get("/admin/dashboard", allow_redirects=False)
        assert resp.status == 302
        assert resp.headers["Location"] == "/admin/login"

    async def test_shell_links_to_active_queues(self, admin_client: WebClient) -> None:
        resp = await admin_client.get("/admin/dashboard")
        body = await resp.text()
        assert '<a class="nav-link" href="/queues">Active Queues</a>' in body


@pytest.mark.asyncio
class TestDashboardJsonEndpoints:
    @pytest.mark.parametrize(("path", "expected_keys"), JSON_ENDPOINTS)
    async def test_endpoint_returns_json(
        self,
        admin_client: WebClient,
        path: str,
        expected_keys: set[str],
    ) -> None:
        resp = await admin_client.get(path)
        assert resp.status == 200
        assert resp.content_type == "application/json"
        body = await resp.text()
        data = json.loads(body)
        assert expected_keys <= set(data.keys())

    async def test_endpoint_accepts_period_and_guild_query_params(
        self,
        admin_client: WebClient,
    ) -> None:
        resp = await admin_client.get("/admin/dashboard/summary?period=7d&guild=12345")
        assert resp.status == 200
        data = await resp.json()
        assert data["period"] == "7d"

    async def test_endpoint_accepts_exclude_guild_filter(
        self,
        admin_client: WebClient,
    ) -> None:
        resp = await admin_client.get("/admin/dashboard/summary?period=all&guild=not:99")
        assert resp.status == 200

    async def test_endpoint_unauthenticated_redirects(self, client: WebClient) -> None:
        resp = await client.get("/admin/dashboard/summary", allow_redirects=False)
        assert resp.status == 302
        assert resp.headers["Location"] == "/admin/login"


@pytest_asyncio.fixture
async def non_owner_admin_client(
    client: WebClient,
    monkeypatch: pytest.MonkeyPatch,
    decoy: Decoy,
    stub: Stub,
) -> WebClient:
    """Return a client logged in as an admin (xid=99) who is not the owner (xid=42)."""
    await configure_admin(monkeypatch)
    is_admin_fake = stub(users, "is_admin")
    decoy.when(await is_admin_fake(user_xid=ANY), ignore_extra_args=True).then_return(True)
    login_resp = await client.get("/admin/login", allow_redirects=False)
    state = parse_qs(urlparse(login_resp.headers["Location"]).query)["state"][0]
    serve_httpx(monkeypatch, discord_oauth(identify_json={"id": "99", "username": "helper"}))
    cb = await client.get(
        f"/admin/oauth/callback?code=abc&state={state}",
        allow_redirects=False,
    )
    assert cb.status == 302
    return client


SQL_CONSOLE_ROLE = "spellbot_sql_console_test"
SQL_CONSOLE_PASSWORD = "sql-console-test"


def worker_database_url(worker_id: str) -> str:
    return Settings().RESOLVED_DATABASE_URL + f"-{worker_id}"


@pytest.fixture
def sql_console_role(
    worker_id: str,
    session_context: object,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    """Point the SQL console at a SELECT-only role, set up as DATABASE.md describes."""
    admin_url = make_url(worker_database_url(worker_id))
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        # Roles are shared by every test worker's database, so another worker may make it first.
        conn.execute(
            text(
                f"""
                DO $$ BEGIN
                    CREATE ROLE {SQL_CONSOLE_ROLE} LOGIN PASSWORD '{SQL_CONSOLE_PASSWORD}';
                EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL;
                END $$
                """,
            ),
        )
        conn.execute(text(f"GRANT USAGE ON SCHEMA public, audit TO {SQL_CONSOLE_ROLE}"))
        conn.execute(
            text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public, audit TO {SQL_CONSOLE_ROLE}"),
        )
        conn.execute(
            text(f"GRANT SELECT ON ALL SEQUENCES IN SCHEMA public, audit TO {SQL_CONSOLE_ROLE}"),
        )
    admin_engine.dispose()
    console_url = admin_url.set(username=SQL_CONSOLE_ROLE, password=SQL_CONSOLE_PASSWORD)
    rendered = console_url.render_as_string(hide_password=False)
    monkeypatch.setattr(settings, "SQL_CONSOLE_DATABASE_URL", rendered)
    return rendered


@pytest.mark.asyncio
@pytest.mark.usefixtures("sql_console_role")
class TestDashboardSqlConsole:
    async def test_owner_sees_console_in_shell(self, admin_client: WebClient) -> None:
        resp = await admin_client.get("/admin/dashboard")
        body = await resp.text()
        assert "SQL Console" in body
        assert "window.SQL_CONSOLE_ENABLED = true" in body

    async def test_non_owner_admin_does_not_see_console(
        self,
        non_owner_admin_client: WebClient,
    ) -> None:
        resp = await non_owner_admin_client.get("/admin/dashboard")
        body = await resp.text()
        assert "SQL Console" not in body
        assert "window.SQL_CONSOLE_ENABLED = false" in body

    async def test_owner_runs_select(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT 1 AS n, 'hi' AS label"},
        )
        assert resp.status == 200
        data = await resp.json()
        assert data["columns"] == ["n", "label"]
        assert data["rows"] == [[1, "hi"]]
        assert data["row_count"] == 1
        assert data["truncated"] is False

    async def test_non_primitive_cell_is_stringified(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT TIMESTAMP '2020-01-02 03:04:05' AS t"},
        )
        assert resp.status == 200
        data = await resp.json()
        # Timestamps aren't JSON primitives, so they come back as strings.
        assert data["rows"] == [["2020-01-02 03:04:05"]]

    async def test_statement_without_result_set(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "DO $$ BEGIN END $$"},
        )
        assert resp.status == 200
        data = await resp.json()
        assert data == {"columns": [], "rows": [], "row_count": 0, "truncated": False}

    async def test_large_int_is_stringified(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT 9007199254740993 AS big"},
        )
        data = await resp.json()
        # Beyond JS's safe integer range, so returned as a string to keep precision.
        assert data["rows"] == [["9007199254740993"]]

    async def test_write_is_rejected_by_read_only_transaction(
        self,
        admin_client: WebClient,
    ) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "CREATE TABLE sql_console_ro_check (id int)"},
        )
        assert resp.status == 400
        data = await resp.json()
        assert "error" in data
        assert "read-only" in data["error"].lower()

    async def test_reads_app_tables(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT count(*) FROM users"},
        )
        assert resp.status == 200
        assert (await resp.json())["rows"] == [[0]]

    async def test_commit_does_not_escape_to_a_write(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "COMMIT; INSERT INTO users (xid, name) VALUES (1, 'x')"},
        )
        assert resp.status == 400
        assert "permission denied" in (await resp.json())["error"]

    async def test_cannot_run_server_programs(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "COPY (SELECT 1) TO PROGRAM 'true'"},
        )
        assert resp.status == 400
        assert "pg_execute_server_program" in (await resp.json())["error"]

    async def test_refuses_a_role_that_can_write(
        self,
        admin_client: WebClient,
        worker_id: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "SQL_CONSOLE_DATABASE_URL", worker_database_url(worker_id))
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT 1"},
        )
        assert resp.status == 400
        assert "can do more than SELECT" in (await resp.json())["error"]

    async def test_off_without_a_console_role(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "SQL_CONSOLE_DATABASE_URL", None)
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT 1"},
        )
        assert resp.status == 400
        assert "SQL console is off" in (await resp.json())["error"]

    async def test_requires_json_content_type(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            data="query=SELECT+1",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert resp.status == 415

    async def test_syntax_error_returns_message(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELEC bogus"},
        )
        assert resp.status == 400
        assert "error" in await resp.json()

    async def test_empty_query_returns_error(self, admin_client: WebClient) -> None:
        resp = await admin_client.post("/admin/dashboard/sql", json={"query": "  ;  "})
        assert resp.status == 400
        assert (await resp.json())["error"] == "Empty query."

    async def test_missing_query_field(self, admin_client: WebClient) -> None:
        resp = await admin_client.post("/admin/dashboard/sql", json={})
        assert resp.status == 400

    async def test_invalid_json_body(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/sql",
            data="not json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status == 400

    async def test_non_owner_admin_forbidden(
        self,
        non_owner_admin_client: WebClient,
    ) -> None:
        resp = await non_owner_admin_client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT 1"},
        )
        assert resp.status == 403

    async def test_unauthenticated_redirects(self, client: WebClient) -> None:
        resp = await client.post(
            "/admin/dashboard/sql",
            json={"query": "SELECT 1"},
            allow_redirects=False,
        )
        assert resp.status == 302
        assert resp.headers["Location"] == "/admin/login"


@pytest.mark.asyncio
class TestDashboardTokens:
    async def test_owner_sees_panel(self, admin_client: WebClient) -> None:
        body = await (await admin_client.get("/admin/dashboard")).text()
        assert 'id="tokenAdmin"' in body

    async def test_non_owner_admin_does_not_see_panel(
        self,
        non_owner_admin_client: WebClient,
    ) -> None:
        body = await (await non_owner_admin_client.get("/admin/dashboard")).text()
        assert 'id="tokenAdmin"' not in body

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            pytest.param("GET", "/admin/dashboard/tokens", id="list"),
            pytest.param("POST", "/admin/dashboard/tokens", id="create"),
            pytest.param("POST", "/admin/dashboard/tokens/revoke", id="revoke"),
        ],
    )
    async def test_non_owner_admin_is_forbidden(
        self,
        non_owner_admin_client: WebClient,
        method: str,
        path: str,
    ) -> None:
        resp = await non_owner_admin_client.request(method, path, json={"scopes": "game", "id": 1})
        assert resp.status == 403

    async def test_create_list_revoke(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/tokens",
            json={"scopes": " game, ", "note": "  Mythic Track  "},
        )
        assert resp.status == 200
        assert resp.headers["Cache-Control"] == "no-store"
        created = await resp.json()
        key = created["key"]
        token = created["token"]
        assert token["scopes"] == "game"
        assert token["note"] == "Mythic Track"
        assert set(token) == {"id", "created_on", "scopes", "note"}

        # The new key works against the API.
        api = await admin_client.post(
            "/api/game/1/verify",
            headers={"Authorization": f"Bearer {key}"},
            json={},
        )
        assert api.status != 403

        listed = await (await admin_client.get("/admin/dashboard/tokens")).json()
        assert listed == {"tokens": [token]}
        assert key not in json.dumps(listed)

        resp = await admin_client.post("/admin/dashboard/tokens/revoke", json={"id": token["id"]})
        assert resp.status == 200
        assert await resp.json() == {"revoked": token["id"]}
        assert await (await admin_client.get("/admin/dashboard/tokens")).json() == {"tokens": []}

        resp = await admin_client.post("/admin/dashboard/tokens/revoke", json={"id": token["id"]})
        assert resp.status == 404

    async def test_create_without_note(self, admin_client: WebClient) -> None:
        resp = await admin_client.post("/admin/dashboard/tokens", json={"scopes": "*", "note": " "})
        assert (await resp.json())["token"]["note"] is None

    @pytest.mark.parametrize(
        "payload",
        [
            pytest.param({"scopes": " , "}, id="blank"),
            pytest.param({"scopes": 5}, id="not-a-string"),
            pytest.param({}, id="missing"),
        ],
    )
    async def test_create_needs_scopes(self, admin_client: WebClient, payload: object) -> None:
        resp = await admin_client.post("/admin/dashboard/tokens", json=payload)
        assert resp.status == 400
        assert await resp.json() == {"error": "Enter at least one scope."}

    @pytest.mark.parametrize("token_id", [None, "1", True])
    async def test_revoke_needs_int_id(self, admin_client: WebClient, token_id: object) -> None:
        resp = await admin_client.post("/admin/dashboard/tokens/revoke", json={"id": token_id})
        assert resp.status == 400

    async def test_form_posts_are_rejected(self, admin_client: WebClient) -> None:
        resp = await admin_client.post("/admin/dashboard/tokens", data={"scopes": "*"})
        assert resp.status == 415

    async def test_invalid_json(self, admin_client: WebClient) -> None:
        resp = await admin_client.post(
            "/admin/dashboard/tokens",
            data="{nope",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status == 400
        assert await resp.json() == {"error": "Invalid JSON body."}

    async def test_non_object_json(self, admin_client: WebClient) -> None:
        resp = await admin_client.post("/admin/dashboard/tokens", json=["scopes"])
        assert resp.status == 400
        assert await resp.json() == {"error": "Expected a JSON object."}


def panel_request(decoy: Decoy, path: str, *, closing: bool = False) -> web.Request:
    transport = decoy.mock(cls=asyncio.Transport)
    decoy.when(transport.is_closing()).then_return(closing)
    return make_mocked_request("GET", path, transport=transport)


async def current_statement_timeout() -> str | None:
    return (await DatabaseSession.execute(text("SHOW statement_timeout"))).scalar()


@pytest.mark.asyncio
class TestDashboardPanelLoading:
    async def test_repeat_request_is_served_from_cache(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        periods: list[str] = []

        async def summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            periods.append(period.period)
            return {"period": period.period}

        monkeypatch.setattr(services.dashboard, "dashboard_summary", summary)
        for _ in range(2):
            resp = await admin_client.get("/admin/dashboard/summary?period=7d")
            assert await resp.json() == {"period": "7d"}
        await admin_client.get("/admin/dashboard/summary?period=all")
        assert periods == ["7d", "all"]

    async def test_cached_panel_expires(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
        freezer: FrozenDateTimeFactory,
    ) -> None:
        calls: list[str] = []

        async def summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            calls.append(period.period)
            return {}

        monkeypatch.setattr(services.dashboard, "dashboard_summary", summary)
        await admin_client.get("/admin/dashboard/summary")
        freezer.tick(dashboard_api.DASHBOARD_PANEL_TTL_S + 1)
        await admin_client.get("/admin/dashboard/summary")
        assert len(calls) == 2

    async def test_live_panel_is_not_kept(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        calls: list[str] = []

        async def queue_depth(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            calls.append(period.period)
            return {}

        monkeypatch.setattr(services.dashboard, "dashboard_queue_depth", queue_depth)
        await admin_client.get("/admin/dashboard/queue-depth")
        await admin_client.get("/admin/dashboard/queue-depth")
        assert len(calls) == 2

    async def test_failed_fetch_is_tried_again(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        calls: list[str] = []

        async def summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            calls.append(period.period)
            if len(calls) == 1:
                raise RuntimeError("boom")
            return {"ok": "yes"}

        monkeypatch.setattr(services.dashboard, "dashboard_summary", summary)
        assert (await admin_client.get("/admin/dashboard/summary")).status == 500
        resp = await admin_client.get("/admin/dashboard/summary")
        assert await resp.json() == {"ok": "yes"}
        assert len(calls) == 2

    async def test_concurrent_requests_share_one_fetch(
        self,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
    ) -> None:
        started, release = asyncio.Event(), asyncio.Event()
        calls: list[str] = []

        async def queue_depth(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            calls.append(period.period)
            started.set()
            await release.wait()
            return {"ok": "yes"}

        # A live panel is never kept once done, so only sharing the running fetch saves a call.
        monkeypatch.setattr(services.dashboard, "dashboard_queue_depth", queue_depth)
        path = "/admin/dashboard/queue-depth"
        first = asyncio.create_task(
            dashboard_api.load_panel(panel_request(decoy, path), "dashboard_queue_depth"),
        )
        second = asyncio.create_task(
            dashboard_api.load_panel(panel_request(decoy, path), "dashboard_queue_depth"),
        )
        await started.wait()
        release.set()
        assert await asyncio.gather(first, second) == [{"ok": "yes"}, {"ok": "yes"}]
        assert len(calls) == 1

    async def test_request_waiting_for_a_slot_reuses_the_fetch_it_waited_on(
        self,
        monkeypatch: pytest.MonkeyPatch,
        decoy: Decoy,
    ) -> None:
        calls: list[str] = []

        async def summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            calls.append(period.period)
            return {"ok": "yes"}

        slots = asyncio.Semaphore(1)
        monkeypatch.setattr(dashboard_api, "dashboard_slots", slots)
        monkeypatch.setattr(services.dashboard, "dashboard_summary", summary)
        path = "/admin/dashboard/summary"
        async with slots:
            # Both queue for the one slot before either can look for a fetch to share.
            first = asyncio.create_task(
                dashboard_api.load_panel(panel_request(decoy, path), "dashboard_summary"),
            )
            second = asyncio.create_task(
                dashboard_api.load_panel(panel_request(decoy, path), "dashboard_summary"),
            )
            await asyncio.sleep(0)
        assert await asyncio.gather(first, second) == [{"ok": "yes"}, {"ok": "yes"}]
        assert len(calls) == 1

    async def test_skips_a_request_whose_client_hung_up(
        self,
        decoy: Decoy,
        stub: Stub,
    ) -> None:
        summary = stub(services.dashboard, "dashboard_summary")
        request = panel_request(decoy, "/admin/dashboard/summary", closing=True)
        resp = await dashboard_api.dashboard_json_endpoint(request, "dashboard_summary")
        assert resp.status == 499
        decoy.verify(await summary(ANY, ANY), times=0)

    async def test_panel_statements_have_a_time_limit(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        async def summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, str | None]:
            return {"timeout": await current_statement_timeout()}

        monkeypatch.setattr(services.dashboard, "dashboard_summary", summary)
        resp = await admin_client.get("/admin/dashboard/summary")
        assert await resp.json() == {"timeout": "50s"}
        # The pool hands back the connection the panel used last, and it lost the limit.
        async with db_session_manager():
            assert await current_statement_timeout() == "0"

    async def test_slow_statement_is_cancelled_and_limit_reset(
        self,
        admin_client: WebClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        errors: list[OperationalError] = []

        async def summary(period: PeriodSpec, opts: GuildFilter) -> dict[str, str]:
            try:
                await DatabaseSession.execute(text("SELECT pg_sleep(5)"))
            except OperationalError as ex:
                errors.append(ex)
                raise
            return {}  # pragma: no cover

        monkeypatch.setattr(dashboard_api, "DASHBOARD_STATEMENT_TIMEOUT_MS", 10)
        monkeypatch.setattr(services.dashboard, "dashboard_summary", summary)
        assert (await admin_client.get("/admin/dashboard/summary")).status == 500
        assert "statement timeout" in str(errors[0])
        async with db_session_manager():
            assert await current_statement_timeout() == "0"
