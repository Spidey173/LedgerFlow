from scripts.generate_audit_report import compute_audit_metrics, generate_audit_report_html


def test_audit_report_computes_counts_from_csv_outputs(tmp_path):
    curated_dir = tmp_path / "curated"
    bad_dir = tmp_path / "bad_records"
    curated_dir.mkdir()
    bad_dir.mkdir()

    (curated_dir / "branches.csv").write_text(
        "branch_id,branch_name\n1,Main\n2,West\n3,East\n",
        encoding="utf-8",
    )
    (bad_dir / "branches_bad.csv").write_text(
        "branch_id,rejection_reason,validation_stage\n"
        "99,Missing Branch Name,Schema Integrity\n",
        encoding="utf-8",
    )

    datasets, source = compute_audit_metrics(
        curated_dir=str(curated_dir),
        bad_records_dir=str(bad_dir),
        db_conn_fn=lambda: None,
    )
    branches = next(d for d in datasets if d["name"] == "branches")
    assert "Pipeline CSV Outputs" in source
    assert branches["curated"] == 3
    assert branches["bad"] == 1
    assert branches["raw"] == 4
    assert branches["pass_rate"] == 75.0
    assert branches["top_reason"] == "Missing Branch Name"

    html_out = generate_audit_report_html(
        curated_dir=str(curated_dir),
        bad_records_dir=str(bad_dir),
        db_conn_fn=lambda: None,
    )
    assert "75.0%" in html_out
    assert "5,868,950" not in html_out


def test_audit_report_falls_back_to_db_when_csvs_missing(tmp_path):
    curated_dir = tmp_path / "empty_curated"
    bad_dir = tmp_path / "empty_bad"
    curated_dir.mkdir()
    bad_dir.mkdir()

    class FakeCursor:
        def execute(self, sql):
            self.last_sql = sql

        def fetchone(self):
            return (12,) if "branches" in self.last_sql else (0,)

        def close(self):
            pass

    class FakeConn:
        def cursor(self):
            return FakeCursor()

        def close(self):
            pass

    datasets, source = compute_audit_metrics(
        curated_dir=str(curated_dir),
        bad_records_dir=str(bad_dir),
        db_conn_fn=lambda: FakeConn(),
    )
    assert "Live PostgreSQL Warehouse" in source
    branches = next(d for d in datasets if d["name"] == "branches")
    assert branches["curated"] == 12
    assert branches["raw"] == 12


def test_audit_report_handles_no_csv_and_no_db(tmp_path):
    curated_dir = tmp_path / "none_curated"
    bad_dir = tmp_path / "none_bad"
    curated_dir.mkdir()
    bad_dir.mkdir()

    html_out = generate_audit_report_html(
        curated_dir=str(curated_dir),
        bad_records_dir=str(bad_dir),
        db_conn_fn=lambda: None,
    )
    assert "No pipeline output or database metrics found yet" in html_out
