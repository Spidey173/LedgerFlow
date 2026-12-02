"""
LedgerFlow — Executive Banking Data Platform & Lakehouse Portal
---------------------------------------------------------------
Loads the dashboard HTML/CSS/JavaScript template from templates/dashboard.html
and provides aggregate payload mapping helpers.
"""

from functools import lru_cache
from pathlib import Path

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "dashboard.html"


def map_dashboard_metrics(payload: dict) -> dict:
    """Validate and map the aggregate-only /dashboard-metrics payload for the dashboard UI."""
    aggs = payload["aggregates"]
    return {
        "active_schema": payload["active_schema"],
        "kpis": payload["kpis"],
        "table_counts": payload["table_counts"],
        "customer_segments": payload["customer_segments"],
        "channel_breakdown": payload["channel_breakdown"],
        "pipeline_run": payload["pipeline_run"],
        "pipeline_runs": payload["pipeline_runs"],
        "tabs": {
            "accounts_by_type": aggs["accounts_by_type"],
            "loans_by_type": aggs["loans_by_type"],
            "channels": payload["channel_breakdown"],
            "segments": payload["customer_segments"],
            "fraud_by_category": aggs["fraud_by_category"],
            "branches_by_state": aggs["branches_by_state"],
        },
    }


@lru_cache(maxsize=1)
def render_dashboard_html() -> str:
    """Read and cache the dashboard HTML template from templates/dashboard.html."""
    return TEMPLATE_PATH.read_text(encoding="utf-8")
