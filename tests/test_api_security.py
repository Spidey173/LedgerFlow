import pytest
from fastapi.testclient import TestClient

from scripts.api import app
import utils.config as config

client = TestClient(app)

def test_health_database_up(monkeypatch):
    """Verify /health runs SELECT 1 and returns 200 when database is reachable."""
    class DummyCursor:
        def __init__(self):
            self.queries = []
        def execute(self, sql):
            self.queries.append(sql)
        def close(self):
            pass

    class DummyConn:
        def __init__(self):
            self.cur = DummyCursor()
        def cursor(self):
            return self.cur
        def close(self):
            pass

    dummy_conn = DummyConn()
    monkeypatch.setattr("scripts.api.get_db", lambda: dummy_conn)

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}
    assert "SELECT 1;" in dummy_conn.cur.queries


def test_health_database_down(monkeypatch):
    """Verify /health returns 503 when PostgreSQL is unavailable."""
    monkeypatch.setattr("scripts.api.get_db", lambda: None)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "down"}


def test_api_keys_required_when_auth_enabled(monkeypatch):
    """Verify startup configuration check rejects empty API_KEYS when auth is enabled."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", True)
    monkeypatch.setattr(config, "API_KEYS", {})
    with pytest.raises(RuntimeError, match="API_KEYS"):
        config.validate_api_auth_config()

def test_health_readiness(monkeypatch):
    """Verify readiness check reports pipeline_run when DB is up and None when DB is down."""
    monkeypatch.setattr("scripts.api.get_db", lambda: None)
    resp_down = client.get("/health/ready")
    assert resp_down.status_code == 200
    data_down = resp_down.json()
    assert data_down["database_connected"] is False
    assert data_down["pipeline_run"] is None

    class DummyCursor:
        def execute(self, sql):
            self.last_sql = sql

        def fetchone(self):
            if "pipeline_runs" in self.last_sql:
                return {
                    "run_timestamp": "2026-11-29T15:00:00+00:00",
                    "dataset_size": 46000,
                    "git_sha": "abc1234",
                }
            return {"count": 100}

        def close(self):
            pass

    class DummyConn:
        def cursor(self):
            return DummyCursor()

        def close(self):
            pass

    monkeypatch.setattr("scripts.api.get_db", lambda: DummyConn())
    resp_up = client.get("/health/ready")
    assert resp_up.status_code == 200
    data_up = resp_up.json()
    assert data_up["database_connected"] is True
    assert data_up["pipeline_run"] == {
        "timestamp": "2026-11-29T15:00:00+00:00",
        "dataset_size": 46000,
        "git_sha": "abc1234",
    }

def test_pagination_bounds(monkeypatch):
    """Verify API enforces safe bounds on limit parameter."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    # Test exceeding max limit (>200)
    response = client.get("/customers?limit=500")
    assert response.status_code == 422  # Pydantic validation error

    # Test negative limit
    response = client.get("/customers?limit=-5")
    assert response.status_code == 422

def test_database_failure_handling_without_demo_mode(monkeypatch):
    """Verify that when DEMO_MODE=False, database failure raises HTTP 503 instead of masking with demo data."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(config, "DEMO_MODE", False)
    # Ensure get_db returns None
    monkeypatch.setattr("scripts.api.get_db", lambda: None)

    response = client.get("/customers")
    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"].lower()

def test_database_failure_handling_with_explicit_demo_mode(monkeypatch):
    """Verify that when DEMO_MODE=True, fallback returns explicitly marked demo data."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr("scripts.api.get_db", lambda: None)

    response = client.get("/customers?limit=5")
    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "demo_mode_cache"
    assert len(data["data"]) <= 5

def test_api_authentication_enforcement(monkeypatch):
    """Verify endpoints enforce Bearer authentication when API_AUTH_ENABLED is True."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", True)
    monkeypatch.setattr(config, "API_KEYS", {
        "read-token-123": "read_only",
        "analyst-token-456": "analyst",
        "admin-token-789": "admin"
    })
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr("scripts.api.get_db", lambda: None)

    # 1. Unauthenticated request must receive 401
    resp_unauth = client.get("/customers")
    assert resp_unauth.status_code == 401

    # 2. Invalid token must receive 401
    resp_invalid = client.get("/customers", headers={"Authorization": "Bearer bad-token"})
    assert resp_invalid.status_code == 401

    # 3. Valid read_only token accesses /customers
    resp_auth = client.get("/customers", headers={"Authorization": "Bearer read-token-123"})
    assert resp_auth.status_code == 200

    # 4. Role authorization: read_only cannot access /dashboard (requires analyst)
    resp_forbidden = client.get("/dashboard", headers={"Authorization": "Bearer read-token-123"})
    assert resp_forbidden.status_code == 403

    # 5. Analyst token can access /dashboard
    resp_allowed = client.get("/dashboard", headers={"Authorization": "Bearer analyst-token-456"})
    assert resp_allowed.status_code == 200

def test_cors_restriction(monkeypatch):
    """Verify configured CORS allowed origins headers."""
    monkeypatch.setattr(config, "ALLOWED_ORIGINS", ["http://localhost:3000"])

    response = client.options("/customers", headers={
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "GET"
    })
    assert response.status_code in (200, 204)


@pytest.mark.parametrize(
    "endpoint",
    [
        "/customers",
        "/customer/1",
        "/accounts",
        "/transactions",
        "/loans",
        "/cards",
        "/customer-360",
        "/dashboard",
    ],
)
def test_routes_close_cursor_before_connection_on_success_and_errors(monkeypatch, endpoint):
    """Verify every DB-backed route closes cursor then connection on success, execute error, fetch error, and cursor error."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(config, "DEMO_MODE", False)

    for mode in ("success", "execute_error", "fetch_error", "cursor_error"):
        events = []

        class TrackingCursor:
            def execute(self, sql, params=None):
                self.last_sql = sql
                if mode == "execute_error":
                    raise RuntimeError("execute boom")

            def fetchall(self):
                if mode == "fetch_error":
                    raise RuntimeError("fetch boom")
                if "customer_segment" in self.last_sql:
                    return [{"customer_segment": "Premium / Low Risk", "count": 1}]
                return [{"id": 1}]

            def fetchone(self):
                if mode == "fetch_error":
                    raise RuntimeError("fetchone boom")
                if "total_accounts" in self.last_sql:
                    return {"total_accounts": 5, "total_customers": 2}
                return {"customer_id": 1}

            def close(self):
                events.append("cursor_close")

        class TrackingConn:
            def cursor(self):
                if mode == "cursor_error":
                    raise RuntimeError("cursor boom")
                return TrackingCursor()

            def close(self):
                events.append("conn_close")

        monkeypatch.setattr("scripts.api.get_db", lambda: TrackingConn())
        resp = client.get(endpoint)

        if mode == "success":
            assert resp.status_code == 200
            assert events == ["cursor_close", "conn_close"]
        elif mode == "cursor_error":
            assert resp.status_code == 503
            assert events == ["conn_close"]
        else:
            assert resp.status_code == 503
            assert events == ["cursor_close", "conn_close"]


def test_create_pg_connection_uses_safe_sql_identifier(monkeypatch):
    """Verify utils.db.create_pg_connection composes SET search_path with psycopg2.sql.Identifier."""
    from pathlib import Path
    from psycopg2 import sql
    import utils.db as db_mod

    executed = []

    class DummyCur:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query):
            executed.append(query)

    class DummyConn:
        def __init__(self):
            self.autocommit = False

        def cursor(self):
            return DummyCur()

        def rollback(self):
            pass

    monkeypatch.setattr(db_mod.psycopg2, "connect", lambda *a, **kw: DummyConn())
    monkeypatch.setattr(db_mod.app_config, "validate_db_credentials", lambda raise_on_missing=True: True)

    for schema_name in ("warehouse", 'my"schema; DROP TABLE x'):
        executed.clear()
        monkeypatch.setenv("DB_SCHEMA", schema_name)
        db_mod.create_pg_connection()
        assert len(executed) == 1
        assert isinstance(executed[0], sql.Composed)
        expected = sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema_name))
        assert executed[0] == expected
        # Confirm sql.Identifier is present in the composed query parts
        assert any(isinstance(part, sql.Identifier) for part in executed[0])

    # Verify screenshot rename, README 6-tab aggregate explorer, and safe default S3 bucket
    repo_root = Path(__file__).resolve().parent.parent
    assert (repo_root / "docs" / "dashboard.png").exists()
    assert not (repo_root / "docs" / "dashboard-placeholder.png").exists()
    readme_text = (repo_root / "README.md").read_text(encoding="utf-8")
    assert "docs/dashboard.png" in readme_text
    assert "dashboard-placeholder.png" not in readme_text
    assert "6-tab searchable aggregate explorer" in readme_text
    assert "7-tab searchable data explorer" not in readme_text

    config_text = (repo_root / "utils" / "config.py").read_text(encoding="utf-8")
    assert "ledgerflow-banking-example" in config_text
    assert "511492912610" not in config_text


def test_health_closes_cursor_before_connection_on_success_and_error(monkeypatch):
    """Verify /health uses managed_cursor to close cursor then connection on both success and failure."""
    for fail_execute in (False, True):
        events = []

        class HealthCursor:
            def execute(self, stmt):
                if fail_execute:
                    raise RuntimeError("db select 1 error")

            def close(self):
                events.append("cursor_close")

        class HealthConn:
            def cursor(self):
                return HealthCursor()

            def close(self):
                events.append("conn_close")

        monkeypatch.setattr("scripts.api.get_db", lambda: HealthConn())
        resp = client.get("/health")
        if fail_execute:
            assert resp.status_code == 503
            assert resp.json() == {"status": "error", "database": "down"}
        else:
            assert resp.status_code == 200
            assert resp.json() == {"status": "ok", "database": "up"}
        assert events == ["cursor_close", "conn_close"]


def test_fastapi_lifespan_startup_and_shutdown(monkeypatch):
    """Verify FastAPI uses lifespan (no deprecated on_event) to validate config, init pool, and close pool."""
    from pathlib import Path
    import scripts.api as api_mod

    api_src = (Path(__file__).resolve().parent.parent / "scripts" / "api.py").read_text(encoding="utf-8")
    assert '@app.on_event("startup")' not in api_src

    lifecycle_events = []
    monkeypatch.setattr(api_mod, "verify_security_config", lambda: lifecycle_events.append("verify"))
    monkeypatch.setattr(api_mod, "init_pg_pool", lambda **kw: lifecycle_events.append("init_pool"))
    monkeypatch.setattr(api_mod, "close_pg_pool", lambda: lifecycle_events.append("close_pool"))

    with TestClient(api_mod.app) as scoped_client:
        assert scoped_client.get("/?format=json").status_code == 200
        assert lifecycle_events == ["verify", "init_pool"]

    assert lifecycle_events == ["verify", "init_pool", "close_pool"]


def test_pg_pool_checkout_return_and_shutdown(monkeypatch):
    """Verify utils.db pool checks out connections, rolls back and returns on close, and closes all on shutdown."""
    import utils.db as db_mod

    pool_events = []

    class FakeRawCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, stmt):
            pass

        def close(self):
            pool_events.append("cursor_close")

    class FakeRawConn:
        def __init__(self, fail_rollback=False):
            self.autocommit = False
            self.closed = False
            self._fail_rollback = fail_rollback

        def cursor(self):
            return FakeRawCursor()

        def rollback(self):
            pool_events.append("rollback")
            if self._fail_rollback:
                raise RuntimeError("broken socket")

    class FakePool:
        def __init__(self, *args, **kwargs):
            self.closed = False
            self._conns = [FakeRawConn(fail_rollback=False), FakeRawConn(fail_rollback=True)]
            pool_events.append("pool_created")

        def getconn(self):
            pool_events.append("getconn")
            return self._conns.pop(0)

        def putconn(self, conn, close=False):
            pool_events.append(("putconn", close))

        def closeall(self):
            self.closed = True
            pool_events.append("closeall")

    db_mod.close_pg_pool()
    monkeypatch.setattr(db_mod, "ThreadedConnectionPool", FakePool)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/bank_dwh")

    # 1. Normal checkout -> managed_cursor -> rollback + putconn(close=False)
    conn1 = db_mod.get_pooled_connection()
    assert conn1 is not None
    with db_mod.managed_cursor(conn1):
        pass
    assert ("putconn", False) in pool_events

    # 2. Broken rollback -> discarded via putconn(close=True)
    conn2 = db_mod.get_pooled_connection()
    assert conn2 is not None
    with db_mod.managed_cursor(conn2):
        pass
    assert ("putconn", True) in pool_events

    # 3. Shutdown closes all pooled connections
    db_mod.close_pg_pool()
    assert "closeall" in pool_events


