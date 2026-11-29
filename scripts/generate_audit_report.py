"""
LedgerFlow — Data Quality & Dead Letter Queue (DLQ) Audit Report Generator
--------------------------------------------------------------------------
Computes entity-level audit metrics directly from pipeline CSV outputs
(data/curated and data/bad_records) or from the PostgreSQL warehouse when
CSV outputs are not mounted.
"""

import csv
import html
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import utils.config as app_config

DATASET_SPECS = [
    ("branches", "Master Lookup"),
    ("employees", "FK: branches"),
    ("customers", "Domain Boundaries"),
    ("accounts", "FK: customers & branches"),
    ("transactions", "Integrity & FK: accounts"),
    ("loans", "FK: customers"),
    ("loan_payments", "Accounting Reconciliation"),
    ("cards", "Dual FK: customer & account"),
    ("card_transactions", "Integrity & FK: cards"),
    ("support_tickets", "Chronology & FK"),
]


def _count_csv_rows(csv_path: str) -> int:
    """Count data rows (excluding header) in a CSV file without loading it into memory."""
    if not os.path.exists(csv_path):
        return 0
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        try:
            next(reader)  # skip header
        except StopIteration:
            return 0
        return sum(1 for _ in reader)


def _inspect_bad_csv(csv_path: str) -> Tuple[int, str, Optional[str]]:
    """Count bad rows and extract the most common rejection_reason and validation_stage."""
    if not os.path.exists(csv_path):
        return 0, "None (0 rejected)", None

    reason_counts: Counter = Counter()
    stage_counts: Counter = Counter()
    total_bad = 0

    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_bad += 1
            reason = (row.get("rejection_reason") or "").strip()
            stage = (row.get("validation_stage") or "").strip()
            if reason:
                reason_counts[reason] += 1
            if stage:
                stage_counts[stage] += 1

    if total_bad == 0:
        return 0, "None (0 rejected)", None

    top_reason = reason_counts.most_common(1)[0][0] if reason_counts else "Validation rule violation"
    top_stage = stage_counts.most_common(1)[0][0] if stage_counts else None
    return total_bad, top_reason, top_stage


def _default_db_conn():
    """Return a psycopg2 connection if configured and reachable, otherwise None."""
    if not app_config.validate_db_credentials(raise_on_missing=False):
        return None
    try:
        import psycopg2
        if app_config.DATABASE_URL:
            return psycopg2.connect(app_config.DATABASE_URL, connect_timeout=2)
        return psycopg2.connect(
            host=app_config.DB_HOST,
            port=app_config.DB_PORT,
            dbname=app_config.DB_NAME,
            user=app_config.DB_USER,
            password=app_config.DB_PASSWORD,
            connect_timeout=2,
        )
    except Exception:
        return None


def compute_audit_metrics(
    curated_dir: Optional[str] = None,
    bad_records_dir: Optional[str] = None,
    db_conn_fn: Optional[Callable] = None,
) -> Tuple[List[Dict], str]:
    """
    Compute audit metrics from local pipeline CSV outputs, falling back to
    PostgreSQL table counts if CSVs are not present.
    """
    cur_dir = curated_dir or app_config.CURATED_DIR
    bad_dir = bad_records_dir or app_config.BAD_RECORDS_DIR
    conn_fn = db_conn_fn or _default_db_conn

    has_csv_outputs = any(
        os.path.exists(os.path.join(cur_dir, f"{name}.csv"))
        or os.path.exists(os.path.join(bad_dir, f"{name}_bad.csv"))
        for name, _ in DATASET_SPECS
    )

    datasets: List[Dict] = []

    if has_csv_outputs:
        for name, default_stage in DATASET_SPECS:
            curated_count = _count_csv_rows(os.path.join(cur_dir, f"{name}.csv"))
            bad_count, top_reason, detected_stage = _inspect_bad_csv(
                os.path.join(bad_dir, f"{name}_bad.csv")
            )
            raw_count = curated_count + bad_count
            pass_rate = round((curated_count / raw_count) * 100, 2) if raw_count > 0 else 0.0
            datasets.append({
                "name": name,
                "raw": raw_count,
                "curated": curated_count,
                "bad": bad_count,
                "pass_rate": pass_rate,
                "stage": detected_stage or default_stage,
                "top_reason": top_reason,
            })
        return datasets, "Pipeline CSV Outputs (data/curated & data/bad_records)"

    conn = conn_fn()
    if conn is not None:
        try:
            cur = conn.cursor()
            for name, default_stage in DATASET_SPECS:
                try:
                    cur.execute(f"SELECT COUNT(*) FROM {name};")
                    curated_count = int(cur.fetchone()[0])
                except Exception:
                    curated_count = 0
                datasets.append({
                    "name": name,
                    "raw": curated_count,
                    "curated": curated_count,
                    "bad": 0,
                    "pass_rate": 100.0 if curated_count > 0 else 0.0,
                    "stage": default_stage,
                    "top_reason": "Warehouse count only (DLQ CSVs not mounted)",
                })
            cur.close()
            return datasets, "Live PostgreSQL Warehouse (Curated Counts)"
        finally:
            try:
                conn.close()
            except Exception:
                pass

    for name, default_stage in DATASET_SPECS:
        datasets.append({
            "name": name,
            "raw": 0,
            "curated": 0,
            "bad": 0,
            "pass_rate": 0.0,
            "stage": default_stage,
            "top_reason": "No pipeline output or DB connection available",
        })
    return datasets, "No pipeline output or database metrics available"


def generate_audit_report_html(
    curated_dir: Optional[str] = None,
    bad_records_dir: Optional[str] = None,
    db_conn_fn: Optional[Callable] = None,
) -> str:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    datasets, metrics_source = compute_audit_metrics(
        curated_dir=curated_dir,
        bad_records_dir=bad_records_dir,
        db_conn_fn=db_conn_fn,
    )

    total_raw = sum(d["raw"] for d in datasets)
    total_curated = sum(d["curated"] for d in datasets)
    total_bad = sum(d["bad"] for d in datasets)
    overall_pass_rate = round((total_curated / total_raw) * 100, 2) if total_raw > 0 else 0.0

    rows_html = ""
    for d in datasets:
        bar_color = "#2B8A3E" if d["pass_rate"] >= 90 else "#D97706"
        rows_html += f"""
        <tr>
            <td style="font-weight: 600; color: #1E293B;">{d['name']}</td>
            <td>{d['raw']:,}</td>
            <td style="color: #2B8A3E; font-weight: 600;">{d['curated']:,}</td>
            <td style="color: #A61C1C; font-weight: 600;">{d['bad']:,}</td>
            <td>
                <div style="display: flex; align-items: center; gap: 8px;">
                    <div style="flex: 1; height: 7px; background: #E2E8F0; border-radius: 4px; overflow: hidden;">
                        <div style="width: {d['pass_rate']}%; height: 100%; background: {bar_color}; border-radius: 4px;"></div>
                    </div>
                    <span style="font-size: 12px; font-weight: 600; color: {bar_color}; min-width: 44px;">{d['pass_rate']}%</span>
                </div>
            </td>
            <td style="font-size: 12px; color: #475569;">{html.escape(d['stage'])}</td>
            <td style="font-size: 12px; color: #64748B;">{html.escape(d['top_reason'])}</td>
        </tr>
        """

    subtitle = (
        f"Verification metrics, rejection root cause analysis, and referential constraints across {total_raw:,} records."
        if total_raw > 0
        else "No pipeline output or database metrics found yet. Run the ETL pipeline or connect PostgreSQL to populate this report."
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>LedgerFlow — Data Quality & DLQ Audit Report</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Segoe+UI:wght@400;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <style>
        :root {{
            --red-primary: #A61C1C;
            --red-dark: #7A1212;
            --bg-page: #F5F6F8;
            --bg-card: #FFFFFF;
            --text-title: #1A1F2C;
            --text-body: #4A5568;
            --text-muted: #718096;
            --border-color: #E2E8F0;
            --green: #2B8A3E;
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'IBM Plex Sans', 'Segoe UI', -apple-system, sans-serif;
            background-color: var(--bg-page);
            color: var(--text-body);
            line-height: 1.5;
            padding-bottom: 48px;
        }}
        .top-navbar {{
            background-color: var(--red-primary);
            color: #FFFFFF;
            padding: 12px 0;
            box-shadow: 0 2px 4px rgba(0,0,0,0.08);
            width: 100%;
        }}
        .nav-container {{
            width: 95%;
            max-width: 1800px;
            margin: 0 auto;
            padding: 0 8px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .brand-section {{
            display: flex;
            align-items: center;
            gap: 12px;
        }}
        .brand-logo {{
            font-weight: 700;
            font-size: 18px;
            color: #FFFFFF;
        }}
        .nav-links {{
            display: flex;
            gap: 10px;
        }}
        .nav-btn {{
            background-color: rgba(255, 255, 255, 0.12);
            color: #FFFFFF;
            padding: 6px 14px;
            border-radius: 4px;
            font-size: 13px;
            font-weight: 600;
            text-decoration: none;
            border: 1px solid rgba(255, 255, 255, 0.2);
        }}
        .nav-btn:hover {{ background-color: rgba(255, 255, 255, 0.25); }}
        .nav-btn-white {{
            background-color: #FFFFFF;
            color: var(--red-primary);
            border: 1px solid #FFFFFF;
        }}
        .main-container {{
            width: 95%;
            max-width: 1800px;
            margin: 20px auto;
            padding: 0 8px 48px;
        }}
        .page-header {{
            background: #FFFFFF;
            border: 1px solid var(--border-color);
            border-left: 5px solid var(--red-primary);
            border-radius: 6px;
            padding: 20px 24px;
            margin-bottom: 22px;
        }}
        .page-header h1 {{
            font-size: 22px;
            font-weight: 700;
            color: var(--text-title);
            margin-bottom: 4px;
        }}
        .page-header p {{
            font-size: 14px;
            color: var(--text-muted);
        }}
        .kpi-row {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 14px;
            margin-bottom: 22px;
        }}
        @media (max-width: 1024px) {{
            .kpi-row {{
                grid-template-columns: repeat(2, 1fr);
            }}
        }}
        @media (max-width: 500px) {{
            .kpi-row {{
                grid-template-columns: 1fr;
            }}
        }}
        .kpi-box {{
            background: #FFFFFF;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 18px 20px;
        }}
        .kpi-box-label {{
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--text-muted);
            margin-bottom: 4px;
        }}
        .kpi-box-val {{
            font-size: 26px;
            font-weight: 700;
            color: var(--text-title);
            font-family: 'IBM Plex Mono', monospace;
        }}
        .kpi-box-sub {{
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 4px;
        }}
        .table-card {{
            background: #FFFFFF;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            overflow: hidden;
            margin-bottom: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.03);
        }}
        .table-card-head {{
            padding: 16px 20px;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .table-card-head h2 {{
            font-size: 15px;
            font-weight: 700;
            color: var(--text-title);
        }}
        .badge-verified {{
            padding: 4px 10px;
            background: #EBFBEE;
            border: 1px solid #D3F9D8;
            color: var(--green);
            font-size: 11px;
            font-weight: 600;
            border-radius: 4px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            text-align: left;
        }}
        th {{
            background: #F8FAFC;
            color: var(--text-muted);
            font-size: 12px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            padding: 11px 16px;
            border-bottom: 1px solid var(--border-color);
        }}
        td {{
            padding: 12px 16px;
            font-size: 13px;
            border-bottom: 1px solid #F1F5F9;
            font-family: 'IBM Plex Mono', monospace;
        }}
        tr:hover td {{
            background-color: #F8FAFC;
        }}
        .info-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 16px;
        }}
        .info-card {{
            background: #FFFFFF;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 20px;
        }}
        .info-card h3 {{
            font-size: 14px;
            font-weight: 700;
            color: var(--red-primary);
            margin-bottom: 12px;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }}
        .info-card ul {{
            padding-left: 18px;
        }}
        .info-card li {{
            font-size: 13px;
            color: var(--text-body);
            margin-bottom: 8px;
        }}
    </style>
</head>
<body>
    <header class="top-navbar">
        <div class="nav-container">
            <div class="brand-section">
                <div class="brand-logo">🏦 LedgerFlow</div>
                <span style="font-size: 11px; opacity: 0.85;">Governance & Audit Trail</span>
                <span style="background: rgba(239, 68, 68, 0.2); border: 1px solid rgba(239, 68, 68, 0.4); color: #fca5a5; font-size: 10.5px; font-weight: 600; padding: 2px 7px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.05em; display: inline-flex; align-items: center; gap: 4px; margin-left: 6px;">
                    <span style="display: inline-block; width: 5px; height: 5px; border-radius: 50%; background: #ef4444;"></span> Synthetic Demo Data
                </span>
            </div>
            <div class="nav-links">
                <a href="/" class="nav-btn nav-btn-white">Executive Dashboard</a>
                <a href="/docs" class="nav-btn">Swagger API Docs</a>
            </div>
        </div>
    </header>

    <div class="main-container">
        <div class="page-header">
            <h1>Data Quality & Dead Letter Queue (DLQ) Audit Report</h1>
            <p>{subtitle}</p>
        </div>

        <!-- Synthetic Demo Data Notice -->
        <div style="background: linear-gradient(135deg, rgba(239, 68, 68, 0.12) 0%, rgba(185, 28, 28, 0.08) 100%); border: 1px solid rgba(239, 68, 68, 0.35); border-radius: 12px; padding: 14px 20px; margin-bottom: 24px; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
            <div style="display: flex; align-items: center; gap: 12px;">
                <span style="font-size: 20px;">🛡️</span>
                <div>
                    <strong style="color: #f87171; font-size: 13px; text-transform: uppercase; letter-spacing: 0.04em;">Notice: Synthetic Benchmark Environment</strong>
                    <p style="margin: 2px 0 0 0; color: #cbd5e1; font-size: 12px; line-height: 1.4;">
                        All audits, data quality rules, and Dead Letter Queue (DLQ) quarantine records reflect <strong>artificially synthesized test datasets</strong> designed to evaluate ETL fault tolerance and referential integrity. No real-world customer or financial data is involved.
                    </p>
                </div>
            </div>
            <span style="font-size: 11px; color: #94a3b8; background: rgba(15, 23, 42, 0.6); padding: 4px 10px; border-radius: 6px; border: 1px solid rgba(255, 255, 255, 0.08); white-space: nowrap;">
                Generated {now_str}
            </span>
        </div>

        <div class="kpi-row">
            <div class="kpi-box">
                <div class="kpi-box-label">Total Ingested Records</div>
                <div class="kpi-box-val">{total_raw:,}</div>
                <div class="kpi-box-sub">10 Relational Datasets</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-box-label">Curated Clean Records</div>
                <div class="kpi-box-val" style="color: var(--green);">{total_curated:,}</div>
                <div class="kpi-box-sub">Loaded to Warehouse</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-box-label">Quarantined (DLQ)</div>
                <div class="kpi-box-val" style="color: var(--red-primary);">{total_bad:,}</div>
                <div class="kpi-box-sub">Isolated with Reason</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-box-label">Overall Pass Rate</div>
                <div class="kpi-box-val">{overall_pass_rate}%</div>
                <div class="kpi-box-sub">Data Quality Integrity</div>
            </div>
        </div>

        <div class="table-card">
            <div class="table-card-head">
                <h2>Entity-Level Data Quality & Quarantine Breakdown</h2>
                <span class="badge-verified">Source: {metrics_source}</span>
            </div>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr>
                            <th>Dataset</th>
                            <th>Raw Ingested</th>
                            <th>Curated Clean</th>
                            <th>Quarantined</th>
                            <th style="min-width: 170px;">Pass Rate</th>
                            <th>Validation Stage</th>
                            <th>Primary Quarantine Root Cause</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html}
                    </tbody>
                </table>
            </div>
        </div>

        <div class="info-grid">
            <div class="info-card">
                <h3>Dead Letter Queue (DLQ) Governance</h3>
                <ul>
                    <li><strong>rejection_reason:</strong> Explicit business logic failure reason (e.g., Credit score out of bounds, Orphan customer FK).</li>
                    <li><strong>validation_stage:</strong> Identifies failing stage (Schema Integrity, Primary Key, Domain Boundary, Accounting Reconciliation).</li>
                    <li><strong>processed_at:</strong> UTC execution timestamp documenting batch origin.</li>
                    <li><strong>Storage:</strong> Isolated locally in <code>data/bad_records/</code> (and optionally uploaded to S3 <code>quarantine/</code>).</li>
                </ul>
            </div>
            <div class="info-card">
                <h3>Security & Load Behavior</h3>
                <ul>
                    <li><strong>AWS SSM Parameter Store:</strong> Decryption keys fetched via KMS-encrypted <code>SecureString</code> when AWS SSM is configured.</li>
                    <li><strong>AES-256 Encrypted Ingestion:</strong> Encrypted ZIP archives decrypted in memory in <code>cloud_aws/secure_ingest.py</code> (currently covering <code>branches</code> and <code>customers</code>).</li>
                    <li><strong>Audited Quarantining:</strong> Invalid records are routed to <code>*_bad.csv</code> with rejection metadata rather than silently discarded.</li>
                    <li><strong>Topological Order:</strong> Dependencies resolved strictly from master branches down to transaction ledgers.</li>
                </ul>
            </div>
        </div>
    </div>
</body>
</html>
"""


if __name__ == "__main__":
    os.makedirs("docs", exist_ok=True)
    report_path = "docs/audit_report.html"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(generate_audit_report_html())
    print(f"Audit report HTML generated successfully at: {report_path}")
