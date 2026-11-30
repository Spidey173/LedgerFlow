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
