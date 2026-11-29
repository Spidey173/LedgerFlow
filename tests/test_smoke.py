import importlib.util

from fastapi.testclient import TestClient

from scripts.api import app


def test_app_routes_smoke():
    """Verify core FastAPI pages and docs routes respond without import or render errors."""
    client = TestClient(app)
    for path in ["/", "/dashboard-ui", "/audit-report", "/docs", "/health/ready"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"


def test_pipeline_modules_import_smoke():
    """Verify core pipeline modules import cleanly (and AWS modules when boto3/pyzipper are installed)."""
    import cloud_aws.flink_transaction_processor  # noqa: F401
    import dags.banking_pipeline_dag  # noqa: F401
    import scripts.load_postgres  # noqa: F401
    import scripts.run_pipeline  # noqa: F401

    if importlib.util.find_spec("boto3") is not None:
        import cloud_aws.glue_banking_etl  # noqa: F401
        import cloud_aws.s3_uploader  # noqa: F401

        if importlib.util.find_spec("pyzipper") is not None:
            import cloud_aws.run_cloud_pipeline  # noqa: F401
            import cloud_aws.secure_ingest  # noqa: F401
