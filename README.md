# 🏦 LedgerFlow — Banking Data Pipeline & Analytical Warehouse

[![CI Pipeline](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml)

**LedgerFlow** validates 10 relational banking datasets in topological order, enforcing exact `decimal.Decimal` monetary arithmetic and routing malformed rows to an audited Dead Letter Queue (DLQ).  
Clean rows bulk-load into a shadow schema (`warehouse_build`) in PostgreSQL 16 via `COPY` without constraints, build PKs, indexes, and FKs (`NOT VALID` then `VALIDATE`) afterwards, and swap into the live `warehouse` schema via `ALTER SCHEMA ... RENAME` inside one short transaction so **readers are not blocked** (proven by `test_real_postgres_non_blocking_concurrent_readers`), with `public.pipeline_runs` lineage tracking.  
A FastAPI service exposes RBAC-protected REST endpoints, live `/health` and `/health/ready` DB probes, a dynamic DLQ audit report, and a DB-backed executive dashboard.

🔗 **[Live Executive Dashboard](https://ledgerflow17.vercel.app/)** | 📑 **[DLQ Audit Report](https://ledgerflow17.vercel.app/audit-report)** | ⚡ **[Swagger API Docs](https://ledgerflow17.vercel.app/docs)** | 📦 **[GitHub Repository](https://github.com/Spidey173/LedgerFlow)**

<!-- Dashboard Screenshot Placeholder: replace path once screenshot is captured -->
> ![LedgerFlow Dashboard Preview](docs/dashboard-placeholder.png)
> *(Dashboard screenshot placeholder — drop your screenshot at `docs/dashboard-placeholder.png`)*

---

## 🏗️ Architecture

```mermaid
flowchart LR
    GEN["Deterministic Generator<br/>(generate_synthetic_data.py)"] -->|"Raw CSVs + fault_manifest.json"| VAL["Topological Validation & Decimal Checks"]
    VAL -->|"Valid Rows"| CUR["Curated CSVs (data/curated/)"]
    VAL -->|"Rejected Rows + Audit Metadata"| DLQ["Dead Letter Queue (data/bad_records/*_bad.csv)"]
    CUR -->|"Bulk COPY (no constraints)"| SHD["Shadow Schema (warehouse_build)"]
    SHD -->|"PK/Idx/FK Validate + ALTER SCHEMA RENAME (non-blocking)"| PG[("PostgreSQL 16 (warehouse)")]
    PG -->|"search_path=warehouse,public"| API["FastAPI Service (/health, /dashboard-metrics, REST API)"]
    CUR --> REP["Audit Report Generator (/audit-report)"]
    DLQ --> REP
    API --> UI["Executive Dashboard (/)"]
```

---

## 🚀 Quickstart (`make demo`)

Run the full stack on a fresh clone using **only Docker and `make`** (no AWS credentials or host Python packages required):

```bash
git clone https://github.com/Spidey173/LedgerFlow.git
cd LedgerFlow
make demo
```

`make demo` starts PostgreSQL 16 and FastAPI, generates 50,000 deterministic rows (`--scale 50000 --seed 42` -> 46,000 clean + 4,000 injected faults), runs the 10-dataset pipeline, loads the warehouse + analytical marts, waits for `/health/ready` (`database_connected: true`), and prints:
- **Dashboard:** `http://localhost:8000/`
- **Audit Report:** `http://localhost:8000/audit-report`
- **Swagger Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health/ready`

*(If ports `5432` or `8000` are already occupied locally, override them: `DEMO_DB_PORT=55432 DEMO_API_PORT=18000 make demo`. Run `make demo-down` to stop containers and remove volumes.)*

---

## 🧪 Fault-Injection Generator & Results

Generated via `python3 scripts/generate_synthetic_data.py --scale 5868950 --seed 42` and verified with `python3 scripts/run_pipeline.py`:
- **Synthetic design note:** The **~8% fault rate and ~92% pass rate are by construction** — `_allocate_fault_counts()` intentionally allocates `round(total_rows * 0.08)` malformed rows per table (including `cross_chunk_duplicate_id` rows spanning the pipeline's chunk boundaries for `transactions`, `loan_payments`, and `card_transactions`) and leaves the remaining ~92% clean so recall and false-positive rate can be measured deterministically.
- **Total raw rows:** `5,868,950` (`5,399,434` clean rows, `469,516` injected faults)
- **Result:** `469,516` injected = `469,516` caught, `0` false positives across all 10 tables (including cross-chunk PK duplicates)

<details>
<summary><strong>Expand full 70-rule fault-injection table (Injected / Caught / False Positives)</strong></summary>

| Table | Fault Type | Validation Stage | Injected | Caught | False Positives |
| :--- | :--- | :--- | ---: | ---: | ---: |
| `branches` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `branches` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `branches` | `missing_name` | Domain Boundary Check | 234 | 234 | 0 |
| `branches` | `missing_city_or_state` | Domain Boundary Check | 234 | 234 | 0 |
| `branches` | `invalid_date` | Format Validation | 234 | 234 | 0 |
| `branches` | `missing_ifsc` | Domain Boundary Check | 234 | 234 | 0 |
| `employees` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `employees` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `employees` | `orphan_branch` | Referential Integrity | 469 | 469 | 0 |
| `employees` | `invalid_role` | Domain Boundary Check | 469 | 469 | 0 |
| `employees` | `non_positive_salary` | Domain Boundary Check | 469 | 469 | 0 |
| `employees` | `invalid_date` | Format Validation | 468 | 468 | 0 |
| `customers` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `customers` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `customers` | `invalid_email` | Format Validation | 3,912 | 3,912 | 0 |
| `customers` | `bad_credit_score` | Domain Boundary Check | 3,912 | 3,912 | 0 |
| `customers` | `non_positive_income` | Domain Boundary Check | 3,911 | 3,911 | 0 |
| `accounts` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `accounts` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `accounts` | `orphan_customer` | Referential Integrity | 4,108 | 4,108 | 0 |
| `accounts` | `negative_balance` | Domain Boundary Check | 4,108 | 4,108 | 0 |
| `accounts` | `invalid_account_type` | Domain Boundary Check | 4,107 | 4,107 | 0 |
| `accounts` | `invalid_status` | Domain Boundary Check | 4,107 | 4,107 | 0 |
| `transactions` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `transactions` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `transactions` | `orphan_account` | Referential Integrity | 32,866 | 32,866 | 0 |
| `transactions` | `non_positive_amount` | Domain Boundary Check | 32,866 | 32,866 | 0 |
| `transactions` | `invalid_txn_type` | Domain Boundary Check | 32,866 | 32,866 | 0 |
| `transactions` | `invalid_channel` | Domain Boundary Check | 32,865 | 32,865 | 0 |
| `transactions` | `invalid_date` | Format Validation | 32,865 | 32,865 | 0 |
| `loans` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `loans` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `loans` | `orphan_customer` | Referential Integrity | 805 | 805 | 0 |
| `loans` | `non_positive_amount` | Domain Boundary Check | 805 | 805 | 0 |
| `loans` | `invalid_interest_rate` | Domain Boundary Check | 805 | 805 | 0 |
| `loans` | `invalid_term_months` | Domain Boundary Check | 804 | 804 | 0 |
| `loans` | `invalid_loan_type` | Domain Boundary Check | 804 | 804 | 0 |
| `loans` | `invalid_status` | Domain Boundary Check | 804 | 804 | 0 |
| `loans` | `invalid_date` | Format Validation | 804 | 804 | 0 |
| `loan_payments` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `loan_payments` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `loan_payments` | `orphan_loan` | Referential Integrity | 9,390 | 9,390 | 0 |
| `loan_payments` | `non_positive_amount` | Domain Boundary Check | 9,390 | 9,390 | 0 |
| `loan_payments` | `reconciliation_mismatch` | Accounting Reconciliation | 9,390 | 9,390 | 0 |
| `loan_payments` | `invalid_late_flag` | Domain Boundary Check | 9,390 | 9,390 | 0 |
| `loan_payments` | `invalid_date` | Format Validation | 9,389 | 9,389 | 0 |
| `cards` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `cards` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `cards` | `orphan_customer` | Referential Integrity | 1,207 | 1,207 | 0 |
| `cards` | `orphan_account` | Referential Integrity | 1,207 | 1,207 | 0 |
| `cards` | `invalid_card_type` | Domain Boundary Check | 1,207 | 1,207 | 0 |
| `cards` | `invalid_status` | Domain Boundary Check | 1,207 | 1,207 | 0 |
| `cards` | `invalid_date` | Format Validation | 1,207 | 1,207 | 0 |
| `cards` | `expiry_before_issue` | Chronological Logic | 1,207 | 1,207 | 0 |
| `cards` | `negative_credit_limit` | Domain Boundary Check | 1,206 | 1,206 | 0 |
| `card_transactions` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `card_transactions` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `card_transactions` | `orphan_card` | Referential Integrity | 41,505 | 41,505 | 0 |
| `card_transactions` | `non_positive_amount` | Domain Boundary Check | 41,505 | 41,505 | 0 |
| `card_transactions` | `missing_merchant_category` | Domain Boundary Check | 41,505 | 41,505 | 0 |
| `card_transactions` | `invalid_date` | Format Validation | 41,504 | 41,504 | 0 |
| `card_transactions` | `invalid_fraud_flag` | Domain Boundary Check | 41,504 | 41,504 | 0 |
| `support_tickets` | `missing_id` | Schema Integrity | 1 | 1 | 0 |
| `support_tickets` | `duplicate_id` | Primary Key Constraint | 2 | 2 | 0 |
| `support_tickets` | `orphan_customer` | Referential Integrity | 939 | 939 | 0 |
| `support_tickets` | `missing_issue_type` | Domain Boundary Check | 939 | 939 | 0 |
| `support_tickets` | `invalid_status` | Domain Boundary Check | 939 | 939 | 0 |
| `support_tickets` | `invalid_date_opened` | Format Validation | 938 | 938 | 0 |
| `support_tickets` | `resolved_before_opened` | Chronological Logic | 938 | 938 | 0 |
| `support_tickets` | `invalid_satisfaction_score` | Domain Boundary Check | 938 | 938 | 0 |
| **TOTAL** | **70 fault rules** | **All stages** | **469,516** | **469,516** | **0** |

</details>

---

## ⚡ Benchmark (3-Run Median)

**Command:** `python3 scripts/benchmark.py --runs 3`

- **Machine:** Darwin 27.2.0 (arm64), Apple M1 (8 logical cores), 8 GB RAM, Python 3.14.6
- **Database:** PostgreSQL 16.15 (shadow-schema bulk `COPY` -> post-load PK/indexes/FK `NOT VALID`+`VALIDATE`+`ANALYZE` -> `ALTER SCHEMA RENAME` swap; readers are not blocked)
- **Dataset:** 5,868,950 raw rows -> 5,399,434 curated rows + 469,516 DLQ rows

| Run | Read (s) | Validate + Transform (s) | Write CSV (s) | COPY into build schema (s) | PK + Indexes + FK Validate + ANALYZE (s) | Schema Swap (s) | Old Schema Drop (s) | DB Load Subtotal (s) | End-to-End Total (s) | COPY Rate (rows/s) | End-to-End (rows/s) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Run 1 | 3.86 | 45.56 | 8.28 | 7.87 | 8.41 | 0.1311 | 0.00 | 16.41 | 74.11 | 686,480 | 79,193 |
| Run 2 | 3.71 | 43.10 | 7.70 | 8.17 | 10.25 | 0.2706 | 1.14 | 19.84 | 74.36 | 660,524 | 78,930 |
| Run 3 | 3.70 | 42.01 | 7.55 | 7.15 | 8.65 | 0.2508 | 1.15 | 17.20 | 70.46 | 754,660 | 83,295 |
| **Median** | **3.71** | **43.10** | **7.70** | **7.87** | **8.65** | **0.2508** | **1.14** | **17.20** | **74.11** | **686,480** | **79,193** |

*(Previous `stg_*` -> `DELETE`/`INSERT SELECT` + `VACUUM` baseline was `146.59s` median end-to-end / `107.20s` DB load; shadow-schema swap cuts DB load by ~6.2x and end-to-end time by ~2x while keeping readers unblocked.)*

---

## 🛠️ Setup, Test & Lint

```bash
# 1. Install dependencies (Python 3.11 or 3.12; see .python-version)
pip install -r requirements-dev.txt

# 2. Run linter and test suite
make lint          # ruff check .
pytest -v tests/   # Runs unit suite locally; live Postgres integration tests run when DB is reachable
```

In CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)), `ruff check .` and unit tests run on **Python 3.11 and 3.12**, and a dedicated **PostgreSQL 16** service job runs `tests/test_postgres_integration.py` with 0 skips (see the CI badge above for live status).

---

## ⚠️ Known Limitations

- **Full Reload via Shadow Schema:** `scripts/load_postgres.py` rebuilds all 10 tables in a shadow schema (`warehouse_build`) and swaps via `ALTER SCHEMA ... RENAME` (readers are not blocked during the build or swap, and no `VACUUM` is needed, though full-table rebuild still requires ~2x temporary disk space during the load).
- **Within-Chunk vs. Cross-Chunk Duplicate PK Semantics:** Within a single chunk (and for non-chunked tables), duplicate primary keys are quarantined using `keep=False` (all copies are rejected to DLQ). Across chunks in streaming tables (`transactions`, `loan_payments`, `card_transactions` at `250k`/`200k`/`300k` rows), `run_entity_pipeline` uses keep-first semantics because chunk *N* is already written to curated CSV before chunk *N+1* is read: the first clean occurrence remains in curated and subsequent occurrences in later chunks are quarantined under `Primary Key Constraint`.
- **No Incremental Upserts / CDC:** Watermark-based delta merges (`INSERT ... ON CONFLICT`) and partition swapping are not implemented.
- **No Schema Evolution:** `sql/schema/create_tables.sql` uses `DROP TABLE ... CASCADE` + `CREATE TABLE` with no migration tool (Alembic/Flyway).
- **No Monitoring Stack:** Beyond structured logs (`logs/`), `pipeline_runs`, `/health`, and `/health/ready`, there are no Prometheus metrics or automated alerting hooks.

## 🗺️ Roadmap / Local-Only Components

- **Reference Airflow DAG ([dags/banking_pipeline_dag.py](dags/banking_pipeline_dag.py)):** DAG definition only; not provisioned by `docker-compose.yml`.
- **Local S3 ETL Simulation ([cloud_aws/glue_banking_etl.py](cloud_aws/glue_banking_etl.py)):** Local `pandas` + `boto3` reference simulation across 5 core entities; does not use PySpark or AWS Glue runtime.
- **Local Stream Simulation ([cloud_aws/flink_transaction_processor.py](cloud_aws/flink_transaction_processor.py)):** Local Python simulation of threshold-based anomaly rules over sample events; does not connect to an Apache Flink cluster.
- **Encrypted ZIP Ingestion ([cloud_aws/secure_ingest.py](cloud_aws/secure_ingest.py)):** Reads `branches.csv` and `customers.csv` from `data/raw/`, packages an AES-256 ZIP, uploads to S3, streams back, and decrypts/loads those two tables in memory via AWS SSM `SecureString`.

---

## 📄 License
Open-source under the [MIT License](LICENSE).
