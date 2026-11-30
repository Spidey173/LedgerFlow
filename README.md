# 🏦 LedgerFlow — Banking Data Pipeline & Analytical Warehouse

[![CI Pipeline](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml)

**LedgerFlow** is a Python & PostgreSQL 16 banking ETL pipeline, Dead Letter Queue (DLQ) auditing system, and FastAPI analytics service across 10 relational datasets. It validates referential integrity in topological dependency order, enforces exact `decimal.Decimal` monetary arithmetic, and loads curated records into PostgreSQL via `COPY` and transactional staging swaps.

🔗 **[Live Executive Dashboard](https://ledgerflow17.vercel.app/)** | 📑 **[DLQ Audit Report](https://ledgerflow17.vercel.app/audit-report)** | ⚡ **[Swagger API Docs](https://ledgerflow17.vercel.app/docs)** | 📦 **[GitHub Repository](https://github.com/Spidey173/LedgerFlow)**

---

## 🛠️ Tech Stack

- **Language & Tooling:** Python 3.11 / 3.12 (`.python-version`: `3.12`), `ruff`, `black`, `pre-commit`
- **ETL & Validation:** `pandas`, `decimal.Decimal` (no `float64` in monetary transforms/reconciliation)
- **Warehouse:** PostgreSQL 16 (`psycopg2-binary`, bulk `COPY`, `stg_*` staging tables, advisory locks)
- **API & UI:** FastAPI, Uvicorn, Pydantic v2, Chart.js (dashboard), Bearer RBAC (`read_only`, `analyst`, `admin`)
- **Cloud / Packaging:** Docker Compose, Vercel Serverless (`api/index.py`), optional AWS S3 / SSM KMS (`boto3`, `pyzipper`)

---

## 🏗️ Architecture

```mermaid
flowchart LR
    RAW["Raw CSVs (10 Banking Entities)"] --> VAL["Topological Validation & Decimal Checks"]
    VAL -->|"Valid Rows"| CUR["Curated CSVs (data/curated/)"]
    VAL -->|"Rejected Rows + Metadata"| DLQ["Dead Letter Queue (data/bad_records/*_bad.csv)"]
    CUR -->|"PostgreSQL COPY"| STG["Staging Tables (stg_*)"]
    STG -->|"Advisory Lock + Single-Tx Swap"| PG[("PostgreSQL 16 Warehouse")]
    PG --> API["FastAPI Service (/health, REST API, /docs)"]
    CUR --> REP["Audit Report Generator (/audit-report)"]
    DLQ --> REP
    API --> UI["Executive Dashboard (/)"]
```

---

## 📁 Folder Structure

```text
.
├── api/index.py                     # Vercel serverless ASGI entrypoint
├── cloud_aws/                       # S3 uploader, SSM ZIP ingest, and local reference simulations
├── dags/banking_pipeline_dag.py     # Reference Airflow DAG definition
├── docs/
│   ├── audit_report.html            # Generated DLQ & quality audit report
│   └── data_dictionary.md           # Table and column definitions
├── scripts/
│   ├── api.py                       # FastAPI service, RBAC auth, /health, /health/ready
│   ├── dashboard_view.py            # Executive dashboard HTML view
│   ├── generate_audit_report.py     # Dynamic CSV/DB audit report builder
│   ├── load_postgres.py             # Bulk COPY + transactional staging swap loader
│   ├── process_*.py                 # 10 entity ETL runners
│   └── run_pipeline.py              # Master topological orchestrator
├── sql/
│   ├── analytics/create_analytics_tables.sql
│   ├── queries/analytics_queries.sql
│   └── schema/create_tables.sql
├── tests/                           # Unit, Decimal precision, security, smoke, and Postgres tests
├── transformation/                  # 10 entity standardization modules (Decimal money types)
├── utils/                           # Config, shared DB/S3/pipeline/money/logging helpers
├── validation/                      # 10 entity validators + shared DLQ metadata builder
├── Dockerfile
├── docker-compose.yml               # PostgreSQL 16 (127.0.0.1) + FastAPI service
├── Makefile
├── pyproject.toml                   # Ruff, Black, and Pytest configuration
├── requirements.txt                 # API runtime dependencies
├── requirements-dev.txt             # Full pipeline, AWS, test, and lint dependencies
└── vercel.json
```

---

## ⚙️ Setup & Environment Variables

### 1. Install Dependencies
```bash
git clone https://github.com/Spidey173/LedgerFlow.git
cd LedgerFlow
python3 -m venv venv && source venv/bin/activate

# API runtime only:
pip install -r requirements.txt

# Full ETL pipeline, tests, and linters:
pip install -r requirements-dev.txt
```

### 2. Environment Variables
Copy `.env.example` to `.env` and configure:

| Variable | Purpose | Default / Notes |
| :--- | :--- | :--- |
| `POSTGRES_PASSWORD` | Postgres & API password in Docker Compose | Required by `docker-compose.yml` |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Direct PostgreSQL connection settings | Defaults: `localhost`, `5432`, `bank_dwh`, `postgres` |
| `DATABASE_URL` | Optional connection URI | Overrides `DB_*` when set |
| `API_AUTH_ENABLED` | Enforce Bearer token RBAC | `true` |
| `API_KEYS` | Comma-separated `<token>:<role>` pairs | Required when `API_AUTH_ENABLED=true` (`read_only`, `analyst`, `admin`) |
| `ALLOWED_ORIGINS` | Allowed CORS origins | `http://localhost:3000,http://localhost:8000,https://ledgerflow17.vercel.app` |
| `DEMO_MODE` | Serve built-in demo fixtures on DB outage | `false` (returns `503` when `false` and DB is down) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `S3_BUCKET_NAME`, `ZIP_DECRYPTION_PASSWORD` | Optional AWS S3 / SSM KMS ingestion | Only needed for `--aws` / `--secure` modes |

---

## ▶️ How to Run

### Docker Compose (PostgreSQL 16 + FastAPI)
```bash
POSTGRES_PASSWORD=your_db_password API_KEYS="read-key:read_only,admin-key:admin" docker compose up --build -d
```
- **Executive Dashboard:** `http://localhost:8000/`
- **Audit Report:** `http://localhost:8000/audit-report`
- **Swagger / ReDoc API Docs:** `http://localhost:8000/docs` and `http://localhost:8000/redoc`
- **Health Checks:** `GET /health` (`SELECT 1` -> `200 {"status":"ok","database":"up"}` or `503`) and `GET /health/ready`

### Local Batch Pipeline & Warehouse Load
Requires raw CSV files in `data/raw/` (gitignored):
```bash
# Run all 10 ETL pipelines in dependency order
python3 scripts/run_pipeline.py

# Load curated CSVs into PostgreSQL via COPY + staging swap
python3 scripts/load_postgres.py

# Regenerate static audit HTML from pipeline outputs or DB
python3 scripts/generate_audit_report.py

# Start FastAPI locally
make api
```

---

## 🧪 How to Test & Lint

```bash
# Run full pytest suite
pytest -v tests/

# Run linter / formatter
make lint      # ruff check .
make format    # black . && ruff check --fix .
```

- **Local test run (without live PostgreSQL):** `67 passed, 4 skipped` (the 4 tests in `tests/test_postgres_integration.py` skip automatically when no Postgres test DB is reachable).
- **CI (`.github/workflows/ci.yml`):** Runs `ruff check .` and unit tests across a **Python 3.11 and 3.12** matrix, plus a dedicated **PostgreSQL 16** service-container job that executes all 4 live Postgres integration tests with 0 skips.

---

## 📊 Observed Pipeline Breakdown (Local Dataset)

Measured from running `python3 scripts/run_pipeline.py` against local `data/raw/*.csv` files:

| Dataset | Raw Ingested | Curated Clean | Quarantined (DLQ) | Pass Rate |
| :--- | :---: | :---: | :---: | :---: |
| `branches` | 11,737 | 10,798 | 939 | 92.00% |
| `employees` | 23,475 | 21,597 | 1,878 | 92.00% |
| `customers` | 146,723 | 134,985 | 11,738 | 92.00% |
| `accounts` | 205,413 | 188,980 | 16,433 | 92.00% |
| `transactions` | 2,054,132 | 1,889,801 | 164,331 | 92.00% |
| `loans` | 70,427 | 64,793 | 5,634 | 92.00% |
| `loan_payments` | 586,895 | 539,943 | 46,952 | 92.00% |
| `cards` | 105,641 | 97,190 | 8,451 | 92.00% |
| `card_transactions` | 2,594,080 | 2,386,554 | 207,526 | 92.00% |
| `support_tickets` | 70,427 | 64,793 | 5,634 | 92.00% |
| **TOTAL** | **5,868,950** | **5,399,434** | **469,516** | **92.00%** |

> Row counts verified from `wc -l data/raw/*.csv data/curated/*.csv data/bad_records/*.csv` (header subtracted).

---

## ⚡ PostgreSQL Load Benchmark

**Command:**
```bash
DB_HOST=127.0.0.1 DB_PORT=5432 DB_NAME=ledgerflow \
  DB_USER=postgres DB_PASSWORD=$DATABASE_URL \
  python3 scripts/load_postgres.py
```

**Machine:** Darwin 27.2.0 (arm64), Apple M1, 8 GB RAM, Python 3.14.6  
**Database:** PostgreSQL 16.16  
**Dataset:** 5,399,434 curated rows across 10 tables  

| Stage | Run 1 | Run 2 | Run 3 | **Median** |
|:------|------:|------:|------:|-------:|
| PostgreSQL COPY (`stg_*` load) | 4.41s | 4.46s | 5.11s | **4.46s** |
| Swap (TRUNCATE + INSERT SELECT) | 77.82s | 74.53s | 82.12s | **77.82s** |
| **Total** | 82.23s | 78.99s | 87.23s | **82.28s** |

PostgreSQL COPY throughput (median): **1,211,109 rows/s**  
No VACUUM ANALYZE needed (TRUNCATE leaves zero dead tuples).

---

## 🗺️ Roadmap / Local-Only Components

- **Reference Airflow DAG (`dags/banking_pipeline_dag.py`):** DAG definition only; not provisioned by `docker-compose.yml`.
- **Local S3 ETL Simulation (`cloud_aws/glue_banking_etl.py`):** Local `pandas` + `boto3` simulation across 5 core entities; does not use PySpark or AWS Glue runtime.
- **Local Stream Simulation (`cloud_aws/flink_transaction_processor.py`):** Local Python simulation of threshold-based anomaly heuristics over sample events; does not connect to an Apache Flink cluster.
- **Encrypted ZIP Ingestion (`cloud_aws/secure_ingest.py`):** Reads `branches.csv` and `customers.csv` from `data/raw/`, creates an AES-256 ZIP, uploads to S3, streams back, and decrypts/loads those two tables in memory via AWS SSM `SecureString`.

## ⚠️ Known Limitations

- **Full Reload on Every Run:** `scripts/load_postgres.py` truncates and re-inserts all 10 tables on every refresh. No incremental or delta-merge path exists yet.
- **No Incremental Upserts / CDC:** Watermark-based delta merges (`INSERT ... ON CONFLICT`) and partition swapping are not implemented.
- **No Schema Evolution:** `sql/schema/create_tables.sql` uses `DROP TABLE ... CASCADE` + `CREATE TABLE` with no migration tool (Alembic/Flyway).
- **No Monitoring Stack:** Beyond structured pipeline logs (`logs/`) and `/health` + `/health/ready`, there are no Prometheus metrics or automated alerting hooks.
- **TRUNCATE swap blocks readers briefly:** The default swap acquires ACCESS EXCLUSIVE on each table for the duration of the INSERT SELECT (up to ~80 s at 5.4 M rows). For 24/7 dashboards, switch to blue-green schema renaming.

---

## 🚀 Deploying to a Hosted PostgreSQL Database

> [!NOTE]
> These are documentation-only commands. Run them against **your own** hosted database.
> Do not point `DATABASE_URL` at a production database without first reviewing the schema changes.

**Step 1 — Apply the schema** (run once, or when `sql/schema/create_tables.sql` changes):
```bash
psql "$DATABASE_URL" -f sql/schema/create_tables.sql
```

**Step 2 — Run the ETL pipeline** to produce curated CSVs (requires `data/raw/*.csv`):
```bash
python3 scripts/run_pipeline.py
```

**Step 3 — Load curated data into the hosted warehouse:**
```bash
# Parse DATABASE_URL (postgresql://user:pass@host:port/dbname) into individual vars,
# then run the loader:
DB_HOST=<host> DB_PORT=<port> DB_NAME=<dbname> \
  DB_USER=<user> DB_PASSWORD=$DATABASE_URL \
  python3 scripts/load_postgres.py
```

Or set the env vars in your hosting provider's dashboard and run:
```bash
python3 scripts/load_postgres.py
```

The loader uses `TRUNCATE + INSERT SELECT` inside a single advisory-locked transaction with automatic rollback on error — the existing data is never touched if anything fails.

---

## 📄 License
Open-source under the [MIT License](LICENSE).
