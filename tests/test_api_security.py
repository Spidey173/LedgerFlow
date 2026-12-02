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


_SAMPLE_ROWS_BY_TABLE = {
    "customer_360": {
        "customer_id": 1,
        "name": "Jane Doe",
        "annual_income": "85000.00",
        "credit_score": 720,
        "total_accounts": 1,
        "total_deposit_balance": "1500.00",
        "total_loans": 1,
        "active_loan_amount": "25000.00",
        "total_cards": 1,
        "total_credit_limit": "5000.00",
        "lifetime_transactions": 10,
        "lifetime_transaction_volume": "1200.00",
        "customer_segment": "Premium / Low Risk",
    },
    "customers": {
        "customer_id": 1,
        "name": "Jane Doe",
        "email": "jane@example.com",
        "annual_income": "85000.00",
        "credit_score": 720,
    },
    "accounts": {
        "account_id": 10,
        "customer_id": 1,
        "branch_id": 1,
        "account_type": "Savings",
        "balance": "1500.00",
        "status": "Active",
    },
    "transactions": {
        "transaction_id": 100,
        "account_id": 10,
        "txn_date": "2026-01-01",
        "txn_type": "Deposit",
        "amount": "250.00",
    },
    "loans": {
        "loan_id": 200,
        "customer_id": 1,
        "branch_id": 1,
        "loan_type": "Home Loan",
        "loan_amount": "25000.00",
        "interest_rate": "6.50",
        "term_months": 120,
        "start_date": "2024-01-01",
        "status": "Active",
    },
    "cards": {
        "card_id": 300,
        "customer_id": 1,
        "account_id": 10,
        "card_type": "Debit",
        "issue_date": "2023-01-01",
        "expiry_date": "2028-01-01",
        "credit_limit": "0.00",
        "status": "Active",
    },
}

_SAMPLE_DASHBOARD_KPIS = {
    "total_customers": 2,
    "total_accounts": 5,
    "total_deposits": "10000.00",
    "total_active_loans": 1,
    "active_loan_portfolio": "25000.00",
    "active_cards": 3,
    "lifetime_transactions": 20,
    "lifetime_card_transactions": 15,
    "total_fraud_transactions": 0,
}


def _sample_row_for_sql(sql_text: str) -> dict:
    for tbl in ("customer_360", "card_transactions", "transactions", "accounts", "loans", "cards", "customers"):
        if tbl in sql_text and tbl in _SAMPLE_ROWS_BY_TABLE:
            return dict(_SAMPLE_ROWS_BY_TABLE[tbl])
    return dict(_SAMPLE_ROWS_BY_TABLE["customers"])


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
                return [_sample_row_for_sql(self.last_sql)]

            def fetchone(self):
                if mode == "fetch_error":
                    raise RuntimeError("fetchone boom")
                if "total_accounts" in self.last_sql:
                    return dict(_SAMPLE_DASHBOARD_KPIS)
                if "COUNT(*) AS total" in self.last_sql:
                    return {"total": 1}
                return _sample_row_for_sql(self.last_sql)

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


@pytest.mark.parametrize(
    "endpoint,table_key,filter_qs,expected_filter_param",
    [
        ("/customers", "customers", "city=Austin", "Austin"),
        ("/accounts", "accounts", "account_type=Savings", "Savings"),
        ("/transactions", "transactions", "account_id=1001", 1001),
        ("/loans", "loans", "status=Active", "Active"),
        ("/cards", "cards", "card_type=Debit", "Debit"),
        ("/customer-360", "customer_360", "segment=Premium", "%Premium%"),
    ],
)
def test_paginated_endpoints_return_full_filtered_total(
    monkeypatch, endpoint, table_key, filter_qs, expected_filter_param
):
    """Verify all 6 paginated endpoints run matching COUNT(*) + SELECT and return total matching rows."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(config, "DEMO_MODE", False)

    base_row = _SAMPLE_ROWS_BY_TABLE[table_key]
    pk_key = next(iter(base_row))
    row1 = {**base_row, pk_key: 1}
    row2 = {**base_row, pk_key: 2}
    row3 = {**base_row, pk_key: 3}
    row4 = {**base_row, pk_key: 4}

    scenarios = [
        # (total_rows, limit, offset, returned_page_rows)
        (50000, 2, 0, [row1, row2]),       # First page
        (50000, 2, 2, [row3, row4]),       # Subsequent page
        (50000, 10, 60000, []),            # Offset beyond available records
        (0, 10, 0, []),                    # Empty table
    ]

    for total_rows, limit, offset, page_rows in scenarios:
        executed = []

        class PaginatedCursor:
            def execute(self, query, params=None):
                executed.append((query, list(params or [])))

            def fetchone(self):
                return {"total": total_rows}

            def fetchall(self):
                return page_rows

            def close(self):
                pass

        class PaginatedConn:
            def cursor(self):
                return PaginatedCursor()

            def close(self):
                pass

        monkeypatch.setattr("scripts.api.get_db", lambda: PaginatedConn())
        resp = client.get(f"{endpoint}?{filter_qs}&limit={limit}&offset={offset}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == total_rows
        assert len(body["data"]) == len(page_rows)
        assert [row[pk_key] for row in body["data"]] == [row[pk_key] for row in page_rows]
        assert body["limit"] == limit
        assert body["offset"] == offset
        assert body["source"] == "live_postgres"

        assert len(executed) == 2
        count_sql, count_params = executed[0]
        data_sql, data_params = executed[1]
        assert count_sql.startswith("SELECT COUNT(*) AS total FROM ")
        assert expected_filter_param in count_params
        assert data_params == [*count_params, limit, offset]
        # Same WHERE filter applied to both COUNT(*) and data SELECT
        assert count_sql.split("WHERE", 1)[1] in data_sql


def test_paginated_endpoints_demo_fallback_returns_full_filtered_total(monkeypatch):
    """Verify DEMO_MODE=True fallback returns full filtered count in total, not just page length."""
    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr("scripts.api.get_db", lambda: None)

    # First page: 5 total demo customers, page size 2
    r1 = client.get("/customers?limit=2&offset=0").json()
    assert r1["total"] == 5
    assert len(r1["data"]) == 2
    assert r1["source"] == "demo_mode_cache"

    # Offset beyond available records: still reports total=5, empty data
    r2 = client.get("/customers?limit=2&offset=10").json()
    assert r2["total"] == 5
    assert r2["data"] == []

    # Filtered demo fallback: Austin matches 1 customer
    r3 = client.get("/customers?city=Austin&limit=2&offset=0").json()
    assert r3["total"] == 1
    assert len(r3["data"]) == 1


def test_openapi_exposes_typed_response_models_and_cors_get_only():
    """Verify main endpoints declare explicit Pydantic response_model schemas and CORS rejects POST."""
    spec = client.get("/openapi.json").json()
    typed_routes = [
        "/customers",
        "/customer/{customer_id}",
        "/accounts",
        "/transactions",
        "/loans",
        "/cards",
        "/customer-360",
        "/dashboard",
        "/dashboard-metrics",
    ]
    for route in typed_routes:
        resp_schema = spec["paths"][route]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        assert "$ref" in resp_schema, f"Route {route} is missing an explicit Pydantic response_model"

    preflight = client.options(
        "/customers",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "POST",
        },
    )
    allowed_methods = preflight.headers.get("access-control-allow-methods", "")
    assert "POST" not in allowed_methods
    assert "GET" in allowed_methods

    # Strict entity schemas declare required fields (not all-Optional _FlexibleRecord)
    schemas = spec["components"]["schemas"]
    assert "customer_id" in schemas["CustomerRecord"]["required"]
    assert "balance" in schemas["AccountRecord"]["required"]
    assert "amount" in schemas["TransactionRecord"]["required"]
    assert "loan_amount" in schemas["LoanRecord"]["required"]
    assert "card_id" in schemas["CardRecord"]["required"]
    assert "customer_segment" in schemas["Customer360Record"]["required"]


def test_api_schemas_preserve_decimal_precision_without_float_drift(monkeypatch):
    """Verify Decimal monetary fields preserve exact precision over JSON without float64 rounding."""
    from decimal import Decimal

    monkeypatch.setattr(config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(config, "DEMO_MODE", False)

    exact_balance = Decimal("9007199254740993.01")

    class PrecisionCursor:
        def execute(self, query, params=None):
            pass

        def fetchone(self):
            return {"total": 1}

        def fetchall(self):
            return [{**_SAMPLE_ROWS_BY_TABLE["accounts"], "balance": exact_balance}]

        def close(self):
            pass

    class PrecisionConn:
        def cursor(self):
            return PrecisionCursor()

        def close(self):
            pass

    monkeypatch.setattr("scripts.api.get_db", lambda: PrecisionConn())
    resp = client.get("/accounts?limit=1&offset=0")
    assert resp.status_code == 200
    assert resp.json()["data"][0]["balance"] == "9007199254740993.01"




