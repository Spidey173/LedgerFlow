# LedgerFlow

A banking ETL pipeline, PostgreSQL 16 warehouse, and FastAPI analytics service for data engineers who need strict monetary validation, audited error quarantine, and non-blocking full refreshes across 10 relational tables.

[![CI Pipeline](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml)

## Demo

🔗 **[Live Executive Dashboard](https://ledgerflow17.vercel.app/)** | 📑 **[DLQ Audit Report](https://ledgerflow17.vercel.app/audit-report)** | ⚡ **[Swagger API Docs](https://ledgerflow17.vercel.app/docs)** | 📦 **[GitHub Repository](https://github.com/Spidey173/LedgerFlow)**

![LedgerFlow Dashboard](docs/dashboard-placeholder.png)

## Key Features

- **Catches bad records before they reach the warehouse:** Validates 10 tables in topological order with exact `Decimal` monetary checks, foreign-key checks, and cross-chunk primary-key deduplication, routing every rejected row with its failure reason to a Dead Letter Queue.
- **Refreshes the warehouse without blocking readers:** Bulk-loads CSVs into a constraint-free shadow schema (`warehouse_build`), builds primary keys, indexes, and foreign keys (`NOT VALID` then `VALIDATE`), and swaps atomically with `ALTER SCHEMA ... RENAME` inside one short transaction.
- **Serves live warehouse metrics with zero hardcoded counts:** Queries PostgreSQL directly for KPIs, channel and risk charts, a 7-tab searchable data explorer, and `public.pipeline_runs` lineage behind Bearer-token RBAC.
- **Reproduces recall and throughput locally:** Generates deterministic synthetic banking datasets (`--scale`, `--seed`) with a fault manifest (8% fault rate / 92% pass rate by construction) and benchmarks all ETL and PostgreSQL load stages across 3 runs.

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

```bash
pip install -r requirements-dev.txt
cp .env.example .env
python3 scripts/generate_synthetic_data.py --scale 50000 --seed 42 && python3 scripts/run_pipeline.py
python3 scripts/load_postgres.py --analytics && uvicorn scripts.api:app --reload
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

For full benchmarks, fault-injection methodology, known limitations, and optional AWS/Airflow components, see [docs/benchmarks_and_architecture.md](docs/benchmarks_and_architecture.md). For the 10-table schema, see [docs/data_dictionary.md](docs/data_dictionary.md). For all REST endpoints, open `/docs` on the live or local server.
