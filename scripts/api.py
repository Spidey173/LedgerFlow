from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query, Request, Depends, status, Security
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional
import os

try:
    from psycopg2.extras import RealDictCursor
except ImportError:
    RealDictCursor = None

import utils.config as app_config
from utils.db import (
    PSYCOPG2_AVAILABLE,
    close_pg_pool,
    get_pooled_connection,
    init_pg_pool,
    managed_cursor,
)
from utils.logger import get_logger
from scripts.dashboard_view import render_dashboard_html
from scripts.demo_data import (
    DEMO_ACCOUNTS,
    DEMO_C360,
    DEMO_CARDS,
    DEMO_CUSTOMERS,
    DEMO_KPIS,
    DEMO_LOANS,
    DEMO_SEGMENTS,
    DEMO_TRANSACTIONS,
)
from scripts.generate_audit_report import generate_audit_report_html
from scripts.schemas import (
    AccountRecord,
    CardRecord,
    Customer360Record,
    CustomerDetailResponse,
    CustomerRecord,
    DashboardMetricsResponse,
    DashboardSummaryResponse,
    LoanRecord,
    PaginatedResponse,
    TransactionRecord,
)

logger = get_logger("api_service")


def verify_security_config():
    if os.getenv("VERCEL"):
        if app_config.API_AUTH_ENABLED and not app_config.API_KEYS:
            logger.warning("API_KEYS is not configured on Vercel; protected endpoints remain locked (401).")
        return
    app_config.validate_api_auth_config()


@asynccontextmanager
async def lifespan(app: FastAPI):
    verify_security_config()
    if PSYCOPG2_AVAILABLE:
        init_pg_pool(cursor_factory=RealDictCursor, connect_timeout=3, logger=logger)
    try:
        yield
    finally:
        close_pg_pool()


app = FastAPI(
    title="LedgerFlow — Banking Data Warehouse API",
    description="REST API exposing curated banking entities, customer 360, and executive analytics for LedgerFlow.",
    version="1.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Restrict CORS to configured origins (no wildcard in production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=app_config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

# Authentication & RBAC setup
bearer_security = HTTPBearer(auto_error=False)

ROLE_PERMISSIONS = {
    "read_only": ["read"],
    "analyst": ["read", "analytics"],
    "admin": ["read", "analytics", "admin"],
}

def require_role(min_role: str = "read_only"):
    """
    Enforces Bearer authentication and role-based authorization when API_AUTH_ENABLED is True.
    When API_AUTH_ENABLED is False (e.g. local dev), requests pass with 'admin' role.
    """
    def dependency(credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_security)):
        if not app_config.API_AUTH_ENABLED:
            return {"role": "admin", "token": "local-dev-bypass"}

        if not credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Provide Bearer token in Authorization header.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = credentials.credentials
        user_role = None

        # Constant-time comparison across configured API keys to prevent timing attack side channels
        import hmac
        for valid_token, role in app_config.API_KEYS.items():
            if hmac.compare_digest(token, valid_token):
                user_role = role
                break

        if not user_role:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired API token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        allowed_perms = ROLE_PERMISSIONS.get(user_role, [])
        required_perm = "admin" if min_role == "admin" else ("analytics" if min_role == "analyst" else "read")

        if required_perm not in allowed_perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden. Role '{user_role}' lacks '{min_role}' privileges.",
            )

        return {"role": user_role, "token": token[:6] + "..."}

    return dependency


def _query_paginated_entity(
    select_clause: str,
    from_and_where_clause: str,
    order_by_clause: str,
    params: list,
    limit: int,
    offset: int,
    demo_records: list,
) -> dict:
    """Execute a COUNT(*) + paginated SELECT with shared error handling and demo fallback."""
    conn = get_db()
    if conn:
        try:
            with managed_cursor(conn) as cursor:
                count_query = f"SELECT COUNT(*) AS total {from_and_where_clause}"
                cursor.execute(count_query, params)
                count_row = cursor.fetchone()
                if isinstance(count_row, dict):
                    raw_total = count_row.get("total") if "total" in count_row else count_row.get("count", 0)
                    total = int(raw_total or 0)
                elif count_row:
                    total = int(count_row[0] or 0)
                else:
                    total = 0

                data_query = f"{select_clause} {from_and_where_clause} {order_by_clause} LIMIT %s OFFSET %s"
                cursor.execute(data_query, [*params, limit, offset])
                rows = cursor.fetchall()
                return {
                    "total": total,
                    "data": rows,
                    "source": "live_postgres",
                    "limit": limit,
                    "offset": offset,
                }
        except Exception as e:
            handle_db_error(str(e))
    else:
        handle_db_error("PostgreSQL connection unavailable")

    sliced = demo_records[offset : offset + limit]
    return {
        "total": len(demo_records),
        "data": sliced,
        "source": "demo_mode_cache",
        "limit": limit,
        "offset": offset,
    }


def get_db():
    if not PSYCOPG2_AVAILABLE:
        return None
    return get_pooled_connection(cursor_factory=RealDictCursor, connect_timeout=3, logger=logger)

def handle_db_error(error_msg: str):
    """
    Called when a database query or connection fails.
    If DEMO_MODE is explicitly enabled, allows fallback with warning.
    Otherwise, raises HTTP 503 Service Unavailable so failures are never silently masked.
    """
    if app_config.DEMO_MODE:
        logger.warning(f"[DEMO MODE FALLBACK] Database query failed ({error_msg}). Serving sanitized demo cache.")
        return
    logger.error(f"[DATABASE FAILURE] Live query failed ({error_msg}). Raising HTTP 503.")
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Database warehouse is currently unavailable: {error_msg}. Live query aborted."
    )

@app.get("/")
def root(request: Request, format: Optional[str] = Query(None)):
    accept_header = request.headers.get("accept", "")
    if format == "json" or ("application/json" in accept_header and "text/html" not in accept_header):
        return JSONResponse({
            "status": "online",
            "service": "LedgerFlow Data Warehouse & AWS Lakehouse API",
            "data_environment": "synthetic demo data (non-production, benchmark workload)",
            "docs": "/docs",
            "redoc": "/redoc",
            "dashboard_ui": "/",
            "audit_report": "/audit-report",
            "auth_enabled": app_config.API_AUTH_ENABLED,
            "demo_mode": app_config.DEMO_MODE,
            "architecture": "Medallion Lakehouse (S3 Bronze -> S3 Silver -> PostgreSQL Warehouse Marts)",
            "entities": ["/customers", "/accounts", "/transactions", "/loans", "/cards", "/customer-360", "/dashboard"]
        })
    return HTMLResponse(render_dashboard_html())

@app.get("/dashboard-ui", response_class=HTMLResponse)
def dashboard_ui():
    """Serves the interactive Glassmorphic Executive Banking Dashboard."""
    return HTMLResponse(render_dashboard_html())

@app.get("/audit-report", response_class=HTMLResponse)
def audit_report():
    """Serves the comprehensive Data Quality & Dead Letter Queue (DLQ) Audit Report."""
    return HTMLResponse(generate_audit_report_html())

@app.get("/health")
def health_check():
    """Health check probe: verifies PostgreSQL connectivity via SELECT 1."""
    conn = get_db()
    if conn:
        try:
            with managed_cursor(conn) as cur:
                cur.execute("SELECT 1;")
            return {"status": "ok", "database": "up"}
        except Exception as exc:
            logger.error(f"Health check SELECT 1 failed: {exc}")
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "error", "database": "down"},
    )

@app.get("/health/ready")
def readiness_check():
    """Readiness probe: validates database connectivity and warehouse operational status."""
    conn = get_db()
    db_connected = False
    table_counts = {}
    pipeline_run = None
    if conn:
        try:
            with managed_cursor(conn) as cur:
                cur.execute("SELECT 1;")
                db_connected = True
                for tbl in ["customers", "accounts", "transactions"]:
                    try:
                        cur.execute(f"SELECT COUNT(*) FROM {tbl};")
                        row = cur.fetchone()
                        table_counts[tbl] = row["count"] if isinstance(row, dict) else row[0]
                    except Exception:
                        pass
                try:
                    cur.execute(
                        "SELECT run_timestamp, dataset_size, git_sha "
                        "FROM pipeline_runs ORDER BY run_id DESC LIMIT 1;"
                    )
                    run_row = cur.fetchone()
                    if run_row:
                        ts = run_row["run_timestamp"] if isinstance(run_row, dict) else run_row[0]
                        size = run_row["dataset_size"] if isinstance(run_row, dict) else run_row[1]
                        sha = run_row["git_sha"] if isinstance(run_row, dict) else run_row[2]
                        pipeline_run = {
                            "timestamp": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
                            "dataset_size": int(size),
                            "git_sha": sha,
                        }
                except Exception:
                    pass
        except Exception:
            db_connected = False

    latest_summary = None
    summary_path = os.path.join(app_config.LOGS_DIR, "latest_pipeline_run.json")
    if os.path.exists(summary_path):
        try:
            import json
            with open(summary_path, "r", encoding="utf-8") as f:
                latest_summary = json.load(f)
        except Exception:
            pass

    return {
        "status": "ready" if (db_connected or app_config.DEMO_MODE) else "degraded",
        "database_connected": db_connected,
        "mode": "live_warehouse" if db_connected else ("demo_mode" if app_config.DEMO_MODE else "disconnected"),
        "table_counts": table_counts,
        "pipeline_run": pipeline_run,
        "latest_pipeline_run": latest_summary,
        "cloud_lakehouse": {
            "provider": "AWS",
            "region": app_config.AWS_DEFAULT_REGION,
            "s3_bucket": app_config.S3_BUCKET_NAME
        }
    }

@app.get("/customers", response_model=PaginatedResponse[CustomerRecord])
def get_customers(
    limit: int = Query(50, ge=1, le=200, description="Page size limit (1 to 200)"),
    offset: int = Query(0, ge=0, description="Offset index"),
    city: Optional[str] = Query(None, max_length=100),
    user_context: dict = Depends(require_role("read_only"))
):
    from_where = "FROM customers WHERE 1=1"
    params = []
    if city:
        from_where += " AND LOWER(city) = LOWER(%s)"
        params.append(city)

    filtered_demo = [c for c in DEMO_CUSTOMERS if c["city"].lower() == city.lower()] if city else DEMO_CUSTOMERS
    return _query_paginated_entity(
        select_clause="SELECT customer_id, name, gender, city, state, email, occupation, annual_income, credit_score, join_date",
        from_and_where_clause=from_where,
        order_by_clause="ORDER BY customer_id",
        params=params,
        limit=limit,
        offset=offset,
        demo_records=filtered_demo,
    )

@app.get("/customer/{customer_id}", response_model=CustomerDetailResponse)
def get_customer_detail(
    customer_id: int,
    user_context: dict = Depends(require_role("read_only"))
):
    if customer_id <= 0:
        raise HTTPException(status_code=400, detail="Invalid customer_id. Must be positive integer.")

    conn = get_db()
    if conn:
        try:
            with managed_cursor(conn) as cursor:
                cursor.execute("SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
                customer = cursor.fetchone()
                if not customer:
                    raise HTTPException(status_code=404, detail=f"Customer #{customer_id} not found.")

                cursor.execute("SELECT * FROM accounts WHERE customer_id = %s", (customer_id,))
                accounts = cursor.fetchall()

                cursor.execute("SELECT * FROM loans WHERE customer_id = %s", (customer_id,))
                loans = cursor.fetchall()

                cursor.execute("SELECT * FROM cards WHERE customer_id = %s", (customer_id,))
                cards = cursor.fetchall()

                cursor.execute("SELECT * FROM customer_360 WHERE customer_id = %s", (customer_id,))
                c360 = cursor.fetchone()

                return {
                    "customer": customer,
                    "customer_360": c360,
                    "accounts": accounts,
                    "loans": loans,
                    "cards": cards,
                    "source": "live_postgres"
                }
        except HTTPException:
            raise
        except Exception as e:
            handle_db_error(str(e))
    else:
        handle_db_error("PostgreSQL connection unavailable")

    cust = next((c for c in DEMO_CUSTOMERS if c["customer_id"] == customer_id), None)
    if not cust:
        raise HTTPException(status_code=404, detail=f"Customer #{customer_id} not found in demo data.")
    accs = [a for a in DEMO_ACCOUNTS if a["customer_id"] == cust["customer_id"]]
    lns = [loan for loan in DEMO_LOANS if loan["customer_id"] == cust["customer_id"]]
    crds = [cd for cd in DEMO_CARDS if cd["customer_id"] == cust["customer_id"]]
    c360 = next((c for c in DEMO_C360 if c["customer_id"] == cust["customer_id"]), None)

    return {
        "customer": cust,
        "customer_360": c360,
        "accounts": accs,
        "loans": lns,
        "cards": crds,
        "source": "demo_mode_cache"
    }

@app.get("/accounts", response_model=PaginatedResponse[AccountRecord])
def get_accounts(
    customer_id: Optional[int] = Query(None, gt=0),
    account_type: Optional[str] = Query(None, max_length=50),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_context: dict = Depends(require_role("read_only"))
):
    from_where = "FROM accounts WHERE 1=1"
    params = []
    if customer_id:
        from_where += " AND customer_id = %s"
        params.append(customer_id)
    if account_type:
        from_where += " AND LOWER(account_type) = LOWER(%s)"
        params.append(account_type)

    filtered_demo = DEMO_ACCOUNTS
    if customer_id:
        filtered_demo = [a for a in filtered_demo if a["customer_id"] == customer_id]
    if account_type:
        filtered_demo = [a for a in filtered_demo if a["account_type"].lower() == account_type.lower()]
    return _query_paginated_entity(
        select_clause="SELECT *",
        from_and_where_clause=from_where,
        order_by_clause="ORDER BY account_id",
        params=params,
        limit=limit,
        offset=offset,
        demo_records=filtered_demo,
    )

@app.get("/transactions", response_model=PaginatedResponse[TransactionRecord])
def get_transactions(
    account_id: Optional[int] = Query(None, gt=0),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_context: dict = Depends(require_role("read_only"))
):
    from_where = "FROM transactions WHERE 1=1"
    params = []
    if account_id:
        from_where += " AND account_id = %s"
        params.append(account_id)

    filtered_demo = [t for t in DEMO_TRANSACTIONS if t["account_id"] == account_id] if account_id else DEMO_TRANSACTIONS
    return _query_paginated_entity(
        select_clause="SELECT *",
        from_and_where_clause=from_where,
        order_by_clause="ORDER BY txn_date DESC, transaction_id DESC",
        params=params,
        limit=limit,
        offset=offset,
        demo_records=filtered_demo,
    )

@app.get("/loans", response_model=PaginatedResponse[LoanRecord])
def get_loans(
    customer_id: Optional[int] = Query(None, gt=0),
    status: Optional[str] = Query(None, max_length=50),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_context: dict = Depends(require_role("read_only"))
):
    from_where = "FROM loans WHERE 1=1"
    params = []
    if customer_id:
        from_where += " AND customer_id = %s"
        params.append(customer_id)
    if status:
        from_where += " AND LOWER(status) = LOWER(%s)"
        params.append(status)

    filtered_demo = DEMO_LOANS
    if customer_id:
        filtered_demo = [loan for loan in filtered_demo if loan["customer_id"] == customer_id]
    if status:
        filtered_demo = [loan for loan in filtered_demo if loan["status"].lower() == status.lower()]
    return _query_paginated_entity(
        select_clause="SELECT *",
        from_and_where_clause=from_where,
        order_by_clause="ORDER BY loan_id",
        params=params,
        limit=limit,
        offset=offset,
        demo_records=filtered_demo,
    )

@app.get("/cards", response_model=PaginatedResponse[CardRecord])
def get_cards(
    customer_id: Optional[int] = Query(None, gt=0),
    card_type: Optional[str] = Query(None, max_length=50),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_context: dict = Depends(require_role("read_only"))
):
    from_where = "FROM cards WHERE 1=1"
    params = []
    if customer_id:
        from_where += " AND customer_id = %s"
        params.append(customer_id)
    if card_type:
        from_where += " AND LOWER(card_type) = LOWER(%s)"
        params.append(card_type)

    filtered_demo = DEMO_CARDS
    if customer_id:
        filtered_demo = [c for c in filtered_demo if c["customer_id"] == customer_id]
    if card_type:
        filtered_demo = [c for c in filtered_demo if c["card_type"].lower() == card_type.lower()]
    return _query_paginated_entity(
        select_clause="SELECT *",
        from_and_where_clause=from_where,
        order_by_clause="ORDER BY card_id",
        params=params,
        limit=limit,
        offset=offset,
        demo_records=filtered_demo,
    )

@app.get("/customer-360", response_model=PaginatedResponse[Customer360Record])
def get_customer_360(
    segment: Optional[str] = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_context: dict = Depends(require_role("analyst"))
):
    from_where = "FROM customer_360 WHERE 1=1"
    params = []
    if segment:
        from_where += " AND customer_segment ILIKE %s"
        params.append(f"%{segment}%")

    filtered_demo = (
        [c for c in DEMO_C360 if segment.lower() in c["customer_segment"].lower()]
        if segment
        else DEMO_C360
    )
    return _query_paginated_entity(
        select_clause="SELECT *",
        from_and_where_clause=from_where,
        order_by_clause="ORDER BY total_deposit_balance DESC",
        params=params,
        limit=limit,
        offset=offset,
        demo_records=filtered_demo,
    )

@app.get("/dashboard", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    user_context: dict = Depends(require_role("analyst"))
):
    """Returns executive dashboard KPIs across the warehouse."""
    conn = get_db()
    if conn:
        try:
            with managed_cursor(conn) as cursor:
                query = """
                SELECT 
                    (SELECT COUNT(*) FROM customers) AS total_customers,
                    (SELECT COUNT(*) FROM accounts) AS total_accounts,
                    (SELECT ROUND(SUM(balance), 2) FROM accounts) AS total_deposits,
                    (SELECT COUNT(*) FROM loans WHERE status = 'Active') AS total_active_loans,
                    (SELECT ROUND(SUM(loan_amount), 2) FROM loans WHERE status = 'Active') AS active_loan_portfolio,
                    (SELECT COUNT(*) FROM cards WHERE status = 'Active') AS active_cards,
                    (SELECT COUNT(*) FROM transactions) AS lifetime_transactions,
                    (SELECT COUNT(*) FROM card_transactions) AS lifetime_card_transactions,
                    (SELECT SUM(is_fraud) FROM card_transactions) AS total_fraud_transactions
                """
                cursor.execute(query)
                kpis = cursor.fetchone()

                cursor.execute("SELECT customer_segment, COUNT(*) AS count FROM customer_360 GROUP BY customer_segment")
                segments = cursor.fetchall()

                if kpis and (kpis.get("total_accounts") or 0) > 0:
                    return {
                        "kpis": kpis,
                        "customer_segments": segments or [],
                        "source": "live_postgres"
                    }
        except Exception as e:
            handle_db_error(str(e))
    else:
        handle_db_error("PostgreSQL connection unavailable")

    return {
        "kpis": DEMO_KPIS,
        "customer_segments": DEMO_SEGMENTS,
        "source": "demo_mode_cache"
    }


@app.get("/dashboard-metrics", response_model=DashboardMetricsResponse)
def get_dashboard_metrics():
    """
    Public aggregate metrics endpoint powering the browser dashboard UI.
    Reads aggregate KPIs, table row counts, customer risk segments, channel breakdown,
    and latest pipeline_runs metadata directly from PostgreSQL without exposing
    row-level customer, account, loan, or fraud records.
    """
    conn = get_db()
    if not conn:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"available": False, "detail": "PostgreSQL warehouse unavailable"},
        )

    try:
        with managed_cursor(conn) as cur:
            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM customers) AS total_customers,
                    (SELECT COUNT(*) FROM accounts) AS total_accounts,
                    (SELECT COALESCE(ROUND(SUM(balance), 2), 0) FROM accounts) AS total_deposits,
                    (SELECT COUNT(*) FROM loans WHERE status = 'Active') AS total_active_loans,
                    (SELECT COALESCE(ROUND(SUM(loan_amount), 2), 0) FROM loans WHERE status = 'Active') AS active_loan_portfolio,
                    (SELECT COUNT(*) FROM cards WHERE status = 'Active') AS active_cards,
                    (SELECT COUNT(*) FROM transactions) AS lifetime_transactions,
                    (SELECT COUNT(*) FROM card_transactions) AS lifetime_card_transactions,
                    (SELECT COALESCE(SUM(is_fraud), 0) FROM card_transactions) AS total_fraud_transactions
                """
            )
            raw_kpis = cur.fetchone() or {}
            kpis = dict(raw_kpis)

            entity_order = [
                ("card_transactions", "Card Txns"),
                ("transactions", "Transactions"),
                ("loan_payments", "Loan Payments"),
                ("accounts", "Accounts"),
                ("customers", "Customers"),
                ("cards", "Cards"),
                ("loans", "Loans"),
                ("support_tickets", "Tickets"),
                ("employees", "Employees"),
                ("branches", "Branches"),
            ]
            table_counts = []
            for tbl, label in entity_order:
                cur.execute(f"SELECT COUNT(*) AS cnt FROM {tbl};")
                cnt_row = cur.fetchone()
                cnt = int(cnt_row["cnt"] if isinstance(cnt_row, dict) else cnt_row[0])
                table_counts.append({"table": tbl, "label": label, "rows": cnt})

            try:
                cur.execute(
                    "SELECT customer_segment, COUNT(*) AS count "
                    "FROM customer_360 GROUP BY customer_segment ORDER BY count DESC;"
                )
                segments = [
                    {"customer_segment": r["customer_segment"], "count": int(r["count"])}
                    for r in cur.fetchall()
                ]
            except Exception:
                conn.rollback()
                cur.execute(
                    """
                    SELECT
                        CASE
                            WHEN credit_score >= 750 THEN 'Premium / Low Risk'
                            WHEN credit_score >= 650 THEN 'Standard / Moderate Risk'
                            ELSE 'Subprime / High Risk'
                        END AS customer_segment,
                        COUNT(*) AS count
                    FROM customers
                    GROUP BY 1
                    ORDER BY count DESC;
                    """
                )
                segments = [
                    {"customer_segment": r["customer_segment"], "count": int(r["count"])}
                    for r in cur.fetchall()
                ]

            pipeline_run = None
            pipeline_runs_history = []
            try:
                cur.execute(
                    "SELECT run_id, run_timestamp, dataset_size, git_sha "
                    "FROM public.pipeline_runs ORDER BY run_id DESC LIMIT 5;"
                )
                run_rows = cur.fetchall()
                for r in run_rows:
                    ts = r["run_timestamp"]
                    entry = {
                        "run_id": int(r["run_id"]),
                        "timestamp": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
                        "dataset_size": int(r["dataset_size"]),
                        "git_sha": r["git_sha"],
                    }
                    pipeline_runs_history.append(entry)
                if pipeline_runs_history:
                    pipeline_run = pipeline_runs_history[0]
            except Exception:
                conn.rollback()

            cur.execute("SELECT current_schema() AS schema_name;")
            schema_row = cur.fetchone()
            active_schema = schema_row["schema_name"] if isinstance(schema_row, dict) else schema_row[0]

            channel_breakdown = []
            try:
                cur.execute(
                    "SELECT COALESCE(channel, 'Unknown') AS channel, COUNT(*) AS count, "
                    "COALESCE(ROUND(SUM(amount), 2), 0) AS volume "
                    "FROM transactions GROUP BY 1 ORDER BY count DESC;"
                )
                channel_breakdown = [
                    {
                        "channel": r["channel"],
                        "count": int(r["count"]),
                        "volume": r["volume"],
                    }
                    for r in cur.fetchall()
                ]
            except Exception:
                conn.rollback()

            def _serialize_rows(rows):
                out = []
                for r in rows:
                    out.append(
                        {
                            k: (v.isoformat() if hasattr(v, "isoformat") else v)
                            for k, v in r.items()
                        }
                    )
                return out

            accounts_by_type = []
            try:
                cur.execute(
                    "SELECT account_type, COUNT(*) AS account_count, "
                    "COALESCE(ROUND(SUM(balance), 2), 0) AS total_balance "
                    "FROM accounts GROUP BY account_type ORDER BY total_balance DESC;"
                )
                accounts_by_type = _serialize_rows(cur.fetchall())
            except Exception:
                conn.rollback()

            loans_by_type = []
            try:
                cur.execute(
                    "SELECT loan_type, status, COUNT(*) AS loan_count, "
                    "COALESCE(ROUND(SUM(loan_amount), 2), 0) AS total_principal, "
                    "COALESCE(ROUND(AVG(interest_rate), 2), 0) AS avg_rate "
                    "FROM loans GROUP BY loan_type, status ORDER BY total_principal DESC;"
                )
                loans_by_type = _serialize_rows(cur.fetchall())
            except Exception:
                conn.rollback()

            fraud_by_category = []
            try:
                cur.execute(
                    "SELECT merchant_category, COUNT(*) AS fraud_count, "
                    "COALESCE(ROUND(SUM(amount), 2), 0) AS fraud_volume "
                    "FROM card_transactions WHERE is_fraud = 1 "
                    "GROUP BY merchant_category ORDER BY fraud_count DESC LIMIT 10;"
                )
                fraud_by_category = _serialize_rows(cur.fetchall())
            except Exception:
                conn.rollback()

            branches_by_state = []
            try:
                cur.execute(
                    "SELECT state, COUNT(*) AS branch_count "
                    "FROM branches GROUP BY state ORDER BY branch_count DESC;"
                )
                branches_by_state = _serialize_rows(cur.fetchall())
            except Exception:
                conn.rollback()

            return {
                "available": True,
                "active_schema": active_schema,
                "kpis": kpis,
                "table_counts": table_counts,
                "customer_segments": segments,
                "channel_breakdown": channel_breakdown,
                "pipeline_run": pipeline_run,
                "pipeline_runs": pipeline_runs_history,
                "aggregates": {
                    "accounts_by_type": accounts_by_type,
                    "loans_by_type": loans_by_type,
                    "fraud_by_category": fraud_by_category,
                    "branches_by_state": branches_by_state,
                },
            }
    except Exception as exc:
        logger.error(f"Failed to load live dashboard metrics: {exc}")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"available": False, "detail": str(exc)},
        )
