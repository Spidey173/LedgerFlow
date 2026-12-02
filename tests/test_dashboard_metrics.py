from fastapi.testclient import TestClient

import scripts.api as api_module
from scripts.dashboard_view import render_dashboard_html


def test_dashboard_view_contains_no_hardcoded_counts():
    html = render_dashboard_html()
    forbidden = [
        "5.86M",
        "$3.98B",
        "$5.46B",
        "55,050",
        "87,177",
        "1,835,551",
        "13,098",
        "720,520",
        "91.75%",
        "1835551",
        "2521980",
        "549015",
        "34871",
        "15121",
        "5058",
        "Jane Doe",
    ]
    for token in forbidden:
        assert token not in html, f"Found hardcoded dashboard value: {token}"
    assert "/dashboard-metrics" in html


def test_dashboard_metrics_returns_503_when_db_unavailable(monkeypatch):
    monkeypatch.setattr(api_module, "get_db", lambda: None)
    client = TestClient(api_module.app)
    resp = client.get("/dashboard-metrics")
    assert resp.status_code == 503
    assert resp.json()["available"] is False


def test_dashboard_metrics_exposes_aggregates_only_no_row_level_data(monkeypatch):
    """Verify /dashboard-metrics returns aggregate KPIs/summaries without row-level PII or financial records."""
    events = []

    class DummyCursor:
        def execute(self, sql):
            self.last_sql = sql

        def fetchone(self):
            s = self.last_sql
            if "total_customers" in s:
                return {
                    "total_customers": 100,
                    "total_accounts": 150,
                    "total_deposits": 500000.0,
                    "total_active_loans": 20,
                    "active_loan_portfolio": 250000.0,
                    "active_cards": 80,
                    "lifetime_transactions": 1000,
                    "lifetime_card_transactions": 1200,
                    "total_fraud_transactions": 5,
                }
            if "COUNT(*) AS cnt" in s:
                return {"cnt": 100}
            if "current_schema()" in s:
                return {"schema_name": "warehouse"}
            return {}

        def fetchall(self):
            s = self.last_sql
            if "customer_segment" in s:
                return [{"customer_segment": "Premium / Low Risk", "count": 40}]
            if "pipeline_runs" in s:
                return [{"run_id": 1, "run_timestamp": "2026-12-01T00:00:00+00:00", "dataset_size": 1000, "git_sha": "abc1234"}]
            if "GROUP BY 1" in s:
                return [{"channel": "UPI", "count": 500, "volume": 25000.0}]
            if "GROUP BY account_type" in s:
                return [{"account_type": "Savings", "account_count": 100, "total_balance": 300000.0}]
            if "GROUP BY loan_type" in s:
                return [{"loan_type": "Home Loan", "status": "Active", "loan_count": 10, "total_principal": 200000.0, "avg_rate": 6.5}]
            if "GROUP BY merchant_category" in s:
                return [{"merchant_category": "Electronics", "fraud_count": 3, "fraud_volume": 1500.0}]
            if "GROUP BY state" in s:
                return [{"state": "NY", "branch_count": 5}]
            return []

        def close(self):
            events.append("cursor_close")

    class DummyConn:
        def cursor(self):
            return DummyCursor()

        def rollback(self):
            pass

        def close(self):
            events.append("conn_close")

    monkeypatch.setattr(api_module, "get_db", lambda: DummyConn())
    client = TestClient(api_module.app)

    resp = client.get("/dashboard-metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert body["kpis"]["total_customers"] == 100
    assert body["kpis"]["total_accounts"] == 150
    assert "samples" not in body
    assert "aggregates" in body
    assert events == ["cursor_close", "conn_close"]

    # Ensure no row-level PII or individual financial fields leak anywhere in payload
    serialized = str(body)
    for forbidden_field in ("annual_income", "credit_score", "customer_id", "account_id", "loan_id", "card_txn_id"):
        assert forbidden_field not in serialized

    # Verify dashboard HTML and mapping helper consume aggregate-only payload without KeyError or old samples fields
    from scripts.dashboard_view import map_dashboard_metrics

    mapped = map_dashboard_metrics(body)
    assert mapped["active_schema"] == "warehouse"
    assert mapped["kpis"]["total_customers"] == 100
    assert set(mapped["tabs"].keys()) == {
        "accounts_by_type",
        "loans_by_type",
        "channels",
        "segments",
        "fraud_by_category",
        "branches_by_state",
    }

    html = render_dashboard_html()
    assert "data.aggregates" in html
    assert "liveSamples" not in html
    assert "data.samples" not in html


def test_dashboard_template_loads_from_any_working_directory(monkeypatch, tmp_path):
    """Verify templates/dashboard.html loads via Path regardless of cwd and serves via / and /dashboard-ui."""
    from scripts.dashboard_view import TEMPLATE_PATH

    assert TEMPLATE_PATH.exists()
    assert TEMPLATE_PATH.name == "dashboard.html"
    assert TEMPLATE_PATH.parent.name == "templates"

    monkeypatch.chdir(tmp_path)
    html = render_dashboard_html()
    assert "<!DOCTYPE html>" in html
    assert "Chart.js" in html or "chart.js" in html
    assert "/dashboard-metrics" in html

    client = TestClient(api_module.app)
    for route in ("/", "/dashboard-ui"):
        resp = client.get(route)
        assert resp.status_code == 200
        assert "<!DOCTYPE html>" in resp.text


def test_render_dashboard_html_uses_lru_cache(monkeypatch):
    """Verify render_dashboard_html caches the static template read via lru_cache(maxsize=1)."""
    from pathlib import Path
    import scripts.dashboard_view as dv

    dv.render_dashboard_html.cache_clear()
    read_calls = 0
    original_read_text = Path.read_text

    def counted_read_text(self, *args, **kwargs):
        nonlocal read_calls
        if self == dv.TEMPLATE_PATH:
            read_calls += 1
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counted_read_text)
    first = dv.render_dashboard_html()
    second = dv.render_dashboard_html()
    assert first == second
    assert read_calls == 1
    assert dv.render_dashboard_html.cache_info().maxsize == 1




