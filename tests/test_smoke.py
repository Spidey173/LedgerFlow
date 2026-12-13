from fastapi.testclient import TestClient

from scripts.api import app


def test_app_routes_smoke():
    """Verify core FastAPI pages and docs routes respond without import or render errors."""
    client = TestClient(app)
    for path in ["/", "/dashboard-ui", "/audit-report", "/docs", "/health/ready"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"


def test_pipeline_modules_import_smoke():
    """Verify core pipeline modules import cleanly."""
    import scripts.load_postgres  # noqa: F401
    import scripts.run_pipeline  # noqa: F401

