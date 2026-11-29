# 🏦 LedgerFlow — Banking Data Pipeline & Analytical Warehouse

[![CI Pipeline](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml)
[![Database](https://img.shields.io/badge/Database-PostgreSQL%2016-blue?style=flat-square&logo=postgresql&logoColor=white)](sql/schema/create_tables.sql)
[![Python](https://img.shields.io/badge/Python-3.11+-yellow?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![AWS S3](https://img.shields.io/badge/AWS-S3%20Storage-orange?style=flat-square&logo=amazons3&logoColor=white)](cloud_aws/s3_uploader.py)
[![Security](https://img.shields.io/badge/Security-KMS%20SecureString-FF9900?style=flat-square&logo=amazonaws&logoColor=white)](cloud_aws/secure_ingest.py)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=flat-square&logo=docker&logoColor=white)](docker-compose.yml)

🔗 **[Live Executive Dashboard](https://ledgerflow17.vercel.app/)** | 📑 **[DLQ Audit Report](https://ledgerflow17.vercel.app/audit-report)** | ⚡ **[Swagger API Docs](https://ledgerflow17.vercel.app/docs)** | 📦 **[GitHub Repository](https://github.com/Spidey173/LedgerFlow)**

---

## ⚡ At A Glance: Problem, Architecture & Scope

| Dimension | Specification |
| :--- | :--- |
| **Problem** | Ingesting multi-million-row financial datasets risks foreign-key dependency deadlocks, unhandled corrupt rows crashing pipeline execution, and plaintext credentials leaking in code. |
| **Architecture** | 4-tier topological dependency ordering across 10 CSV entities, exact `Decimal` monetary parsing/reconciliation, an audited Dead Letter Queue (`data/bad_records/*_bad.csv`), and bulk **PostgreSQL COPY** loading via `stg_*` staging tables. |
| **Scope & Boundaries** | **Live / Runnable Stack**: Docker Compose runs **PostgreSQL 16** and the **FastAPI** service (`GET /health`, REST endpoints, executive dashboard, and audit report). The 10-dataset batch ETL and bulk loader run locally via Python (`scripts/run_pipeline.py`, `scripts/load_postgres.py`). **Live UI**: Executive dashboard hosted on Vercel (`DEMO_MODE` preview when DB is absent). |
| **Test Suite** | Run `pytest -v` (unit tests for data quality, `Decimal` money precision, API security, and staged refresh logic, plus 4 live PostgreSQL integration tests that execute when Postgres is running). |

---

## 🏗️ Architecture Slice: Ingestion DAG & Binary COPY

```text
┌─────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐       Valid rows (~5.15M)
│  AWS S3 Archive │ ────► │ AWS SSM KMS Decryption │ ────► │ 4-Tier Topological DAG │ ──────────────────────────► PostgreSQL 16 (Binary COPY)
│ (5.86M Encrypted│       │ (In-Memory AES-256)    │       │ (Lookups→Cust→Acc→Tx)  │                             (~42,000 rows/s)
└─────────────────┘       └────────────────────────┘       └───────────┬────────────┘
                                                                       │ Malformed rows (720k+)
                                                                       ▼
                                                           ┌────────────────────────┐
                                                           │ S3 Dead Letter Queue   │ ──► Public Audit Report
                                                           │ (quarantine/*_bad.csv) │     (rejection_reason & stage)
                                                           └────────────────────────┘
```

* **Integrity**: Enforces topological load order across all 10 relational tables and routes invalid records to `data/bad_records/*_bad.csv` with `rejection_reason` and `validation_stage` metadata.

---

## 🚀 Quickstart

```bash
# 1. Clone repository & setup virtual environment
git clone https://github.com/Spidey173/LedgerFlow.git
cd LedgerFlow
python3 -m venv venv && source venv/bin/activate

# 2. Install runtime & development dependencies
pip install -r requirements-dev.txt

# 3. Run automated tests
pytest -v

# 4. Run pipeline in dependency order (requires raw CSVs in data/raw/)
./run_all.sh
```

---

## 📊 Dataset & Ingestion Breakdown (5.86M Records)

| Dataset | Raw Ingested | Clean Records | Bad Records (DLQ) | Pass Rate | Primary Rejection Reason Caught |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`branches`** | 150 | 150 | 0 | **100.0%** | Master lookup entity (zero anomalies) |
| **`employees`** | 1,800 | 1,800 | 0 | **100.0%** | Master lookup entity (zero anomalies) |
| **`customers`** | 60,000 | 55,050 | 4,950 | **91.75%** | Credit score out of bounds (< 300 or > 850); invalid email |
| **`accounts`** | 95,000 | 87,177 | 7,823 | **91.77%** | Orphan customer ID; unapproved account status |
| **`transactions`** | 2,000,000 | 1,835,551 | 164,449 | **91.78%** | Orphan account ID; non-positive transaction amount |
| **`loans`** | 22,000 | 20,137 | 1,863 | **91.53%** | Interest rate out of bounds; orphan customer ID |
| **`loan_payments`** | 600,000 | 549,015 | 50,985 | **91.50%** | Principal + Interest != Total amount paid (> $0.05 tolerance) |
| **`cards`** | 65,000 | 54,643 | 10,357 | **84.07%** | Orphan account ID; expiry date preceding issue date |
| **`card_transactions`** | 3,000,000 | 2,521,980 | 478,020 | **84.07%** | Orphan card ID; negative transaction amount |
| **`support_tickets`** | 25,000 | 22,927 | 2,073 | **91.71%** | Resolved date earlier than open date; satisfaction score > 5 |
| **TOTAL** | **5,868,950** | **5,148,430** | **720,520** | **87.72%** | **Quarantined with audit metadata** |

---

## 📚 Appendices & Deep Design Rationale

<details>
<summary><strong>1. Execution Options (AWS Cloud & Docker)</strong></summary>

- **Encrypted ZIP Ingestion (AWS SSM + `branches` & `customers`)**:
  ```bash
  ./run_all.sh --secure
  ```
  Packages `branches.csv` and `customers.csv` from `data/raw/` into an AES-256 encrypted ZIP, uploads it to S3, streams the archive back from S3, retrieves the decryption password from AWS SSM Parameter Store (`/ledgerflow/zip_password`), and decrypts/loads those two tables in memory without extracting plaintext CSVs from the downloaded archive.
- **AWS S3 Upload & Local Reference Simulation**:
  ```bash
  ./run_all.sh --aws
  ```
  Uploads local raw CSVs to AWS S3 (`s3://.../bronze/raw/`) and runs the local `pandas`/`boto3` S3 ETL simulation (`cloud_aws/glue_banking_etl.py`) plus the local stream-processing simulation (`cloud_aws/flink_transaction_processor.py`).
- **Docker Compose Stack**:
  ```bash
  docker compose up --build -d
  ```
  Spins up PostgreSQL 16 (bound to `127.0.0.1`) and FastAPI on `http://localhost:8000` (requires `POSTGRES_PASSWORD` and `API_KEYS` when auth is enabled).
</details>

<details>
<summary><strong>2. Configuration & Security Architecture</strong></summary>

- **Zero Hardcoded Credentials**: Passwords and secrets are retrieved from environment variables or AWS SSM KMS SecureString parameters.
- **RBAC API Guards**:
  - `read_only`: Access to customer and transaction endpoints.
  - `analyst`: Access to executive KPI aggregations and Customer 360 views.
  - `admin`: Administrative configuration and pipeline management.
- **Log Sanitization**: `SensitiveDataFilter` scrubs authorization tokens, connection URIs, and passwords from console and file outputs.
- **Query Bounds**: Endpoints enforce strict pagination bounds (`ge=1, le=200`) to prevent memory exhaustion.
</details>

<details>
<summary><strong>3. Non-Destructive Staged Refreshes & Concurrency Locks</strong></summary>

- **PostgreSQL Advisory Locks**: Pipeline execution requests an application-level advisory lock (`pg_try_advisory_lock`) to prevent concurrent pipeline workers from corrupting staging tables.
- **Atomic Staged Swaps**: New feeds are loaded via `COPY` into temporary staging tables (`stg_*`). After staging row-count checks pass, a single PostgreSQL transaction executes `DELETE` + `INSERT` from `stg_*` into the target tables so concurrent `SELECT` readers continue seeing the prior committed snapshot with no empty-table window (and any failure rolls back cleanly).
</details>

---

## 🗺️ Roadmap / Local-Only Components

The following modules exist in the repository as local reference implementations or simulations and are **not** started by `docker-compose.yml` or required in the runtime dependencies:

- **Apache Airflow DAG ([dags/banking_pipeline_dag.py](file:///Users/spidey./Downloads/Spidey/Ledgerflow/dags/banking_pipeline_dag.py))**: Reference DAG definition only; requires an external Airflow installation to schedule/run.
- **Local S3 ETL Simulation ([cloud_aws/glue_banking_etl.py](file:///Users/spidey./Downloads/Spidey/Ledgerflow/cloud_aws/glue_banking_etl.py))**: Local `pandas` + `boto3` reference simulation covering 5 core entities (`branches`, `employees`, `customers`, `accounts`, `transactions`); does not use PySpark or the AWS Glue runtime.
- **Local Stream Simulation ([cloud_aws/flink_transaction_processor.py](file:///Users/spidey./Downloads/Spidey/Ledgerflow/cloud_aws/flink_transaction_processor.py))**: Local Python simulation of threshold-based transaction anomaly rules over sample events; does not connect to an Apache Flink / PyFlink cluster or Kafka stream.
- **Incremental Loads, Schema Migrations & Production Observability**: Planned for future iterations (see Known Limitations below).

---

## ⚠️ Known Limitations

- **Full Reload on Every Run**: `scripts/load_postgres.py` replaces all 10 tables on each refresh (`DELETE` + `INSERT` from `stg_*`), generating full-table WAL writes and requiring `VACUUM ANALYZE`.
- **No Incremental Upserts / CDC**: Watermark-based delta ingestion (`INSERT ... ON CONFLICT`) and partition attachment are not implemented.
- **No Schema Evolution**: Table definitions in `sql/schema/create_tables.sql` use `DROP TABLE ... CASCADE` + `CREATE TABLE`; there is no migration tool (e.g., Alembic or Flyway).
- **No Monitoring / Alerting Stack**: Beyond structured log files (`logs/`) and the `GET /health` / `GET /health/ready` API probes, there are no Prometheus metrics, dashboards, or automated alerting hooks.

---

## 📄 License
This project is open-source under the [MIT License](LICENSE).
