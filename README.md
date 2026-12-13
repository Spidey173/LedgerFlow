# LedgerFlow

A banking ETL pipeline, PostgreSQL 16 warehouse, and FastAPI analytics service for data engineers who need strict monetary validation, audited error quarantine, and non-blocking full refreshes across 10 relational tables.

[![CI Pipeline](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml)

## Demo

🔗 **[Live Executive Dashboard](https://ledgerflow-etl.vercel.app/)** | 📑 **[DLQ Audit Report](https://ledgerflow-etl.vercel.app/audit-report)** | ⚡ **[Swagger API Docs](https://ledgerflow-etl.vercel.app/docs)** | 📦 **[GitHub Repository](https://github.com/Spidey173/LedgerFlow)**

![LedgerFlow Dashboard](docs/dashboard.png)

## Key Features

- **6.2x faster, zero-downtime PostgreSQL refreshes:** Replaced row-by-row `DELETE`/`INSERT` with shadow-schema bulk `COPY` (`686k rows/s`), post-load PK/index/FK validation, and an atomic `0.25s` `ALTER SCHEMA RENAME` swap—cutting 5.86M-row DB loads from `107.20s` to `17.20s` (`74.11s` end-to-end) without blocking concurrent readers.
- **100% fault recall with zero false positives:** Validates 10 relational banking tables in topological order using exact `Decimal` monetary math, foreign-key checks, and cross-chunk primary-key deduplication, routing every rejected row with its exact reason to an audited Dead Letter Queue.
- **Live warehouse API and dashboard:** Serves real-time PostgreSQL KPIs, risk/channel charts, a 6-tab searchable aggregate explorer, and `public.pipeline_runs` lineage behind Bearer-token RBAC (`read_only`, `analyst`, `admin`) and `/health/ready` probes—with zero hardcoded dashboard numbers.
- **One-command reproducible demo and CI:** Ships with `make demo` (Docker + PostgreSQL 16 + FastAPI), a deterministic synthetic generator (`--scale`, `--seed`, 8% fault / 92% pass rate by construction), a 3-run benchmark script, and GitHub Actions CI with a live PostgreSQL 16 test job.

## Tech Stack

Python 3.11/3.12, Pandas, Decimal, PostgreSQL 16, FastAPI, Uvicorn, Chart.js, Docker, Pytest, Ruff

## Quick Start

### Option 1: Docker (zero local Python or PostgreSQL setup)

```bash
git clone https://github.com/Spidey173/LedgerFlow.git
cd LedgerFlow
make demo
```

Opens the live dashboard at `http://localhost:8000/`, Swagger docs at `http://localhost:8000/docs`, and audit report at `http://localhost:8000/audit-report`.

### Option 2: Local Python (requires PostgreSQL 16)

**macOS / Linux:**
```bash
python3.12 -m venv .venv && source .venv/bin/activate
make install
cp .env.example .env
python scripts/generate_synthetic_data.py --scale 50000 --seed 42 && python scripts/run_pipeline.py
python scripts/load_postgres.py --analytics && uvicorn scripts.api:app --reload
```

**Windows (PowerShell):**
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip; pip install -r requirements-dev.txt
Copy-Item .env.example .env
python scripts/generate_synthetic_data.py --scale 50000 --seed 42; python scripts/run_pipeline.py
python scripts/load_postgres.py --analytics; uvicorn scripts.api:app --reload
```

### Required Environment Variables

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Yes (or `DB_*`) | — | PostgreSQL connection URI (takes precedence over `DB_*`) |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | If no URI | `localhost`, `5432`, `bank_dwh`, `postgres`, `""` | Individual PostgreSQL connection fields |
| `DB_SCHEMA` | No | `warehouse` | Active serving schema placed first in `search_path` |
| `API_AUTH_ENABLED` | No | `true` | Enables Bearer-token authentication on protected API routes |
| `API_KEYS` | When auth is `true` | — | Comma-separated `token:role` pairs (`read_only`, `analyst`, `admin`) |

## Architecture

```mermaid
flowchart LR
    GEN["Synthetic Generator<br/>(generate_synthetic_data.py)"] -->|Raw CSVs + manifest| VAL["Topological Validation<br/>& Decimal Checks"]
    VAL -->|Valid rows| CUR["Curated CSVs"]
    VAL -->|Rejected rows| DLQ["Dead Letter Queue"]
    CUR -->|Bulk COPY| SHD["Shadow Schema<br/>(warehouse_build)"]
    SHD -->|PK, Indexes, FK Validate<br/>+ ALTER SCHEMA RENAME| PG[("PostgreSQL 16<br/>(warehouse)")]
    PG -->|search_path| API["FastAPI + Live Dashboard"]
    CUR --> REP["Audit Report Generator"]
    DLQ --> REP
```

For full 3-run benchmarks, shadow-schema load details, and fault-injection methodology, see [docs/benchmarks_and_architecture.md](docs/benchmarks_and_architecture.md). For the 10-table schema, see [docs/data_dictionary.md](docs/data_dictionary.md). For all REST endpoints, open `/docs` on the live or local server.
