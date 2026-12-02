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


def test_airflow_dag_dependencies_and_acyclicity():
    """Parse dags/banking_pipeline_dag.py and verify branch->accounts/loans/employees edges and acyclicity."""
    import ast
    from collections import defaultdict, deque
    from pathlib import Path

    dag_path = Path(__file__).resolve().parent.parent / "dags" / "banking_pipeline_dag.py"
    tree = ast.parse(dag_path.read_text(encoding="utf-8"), filename=str(dag_path))

    def _extract_names(node):
        if isinstance(node, ast.Name):
            return [node.id]
        if isinstance(node, (ast.List, ast.Tuple)):
            return [elt.id for elt in node.elts if isinstance(elt, ast.Name)]
        return []

    edges = defaultdict(set)
    nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.RShift):
            left_names = _extract_names(node.left)
            right_names = _extract_names(node.right)
            for u in left_names:
                nodes.add(u)
                for v in right_names:
                    nodes.add(v)
                    edges[u].add(v)

    # Required upstream dependencies
    assert {"process_employees", "process_accounts", "process_loans"}.issubset(edges["process_branches"])
    assert {"process_accounts", "process_loans", "process_support_tickets", "process_cards"}.issubset(edges["process_customers"])
    assert {"process_transactions", "process_cards"}.issubset(edges["process_accounts"])
    assert "process_loan_payments" in edges["process_loans"]
    assert "process_card_transactions" in edges["process_cards"]

    # Topological sort (Kahn's algorithm) proves zero circular dependencies
    in_degree = {n: 0 for n in nodes}
    for u, targets in edges.items():
        for v in targets:
            in_degree[v] += 1
    queue = deque([n for n, deg in in_degree.items() if deg == 0])
    visited = 0
    while queue:
        curr = queue.popleft()
        visited += 1
        for nxt in edges[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)
    assert visited == len(nodes), "Circular dependency detected in Airflow DAG!"

