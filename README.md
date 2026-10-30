# 🏦 LedgerFlow — Banking Data Pipeline & Analytical Warehouse

[![CI Pipeline](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/LedgerFlow/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/Pytest-55%20Tests%20Passing-brightgreen?style=flat-square&logo=pytest)](tests/)
[![Database](https://img.shields.io/badge/Database-PostgreSQL%2016-blue?style=flat-square&logo=postgresql&logoColor=white)](sql/schema/create_tables.sql)
[![Python](https://img.shields.io/badge/Python-3.11+-yellow?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![AWS S3](https://img.shields.io/badge/AWS-S3%20Lakehouse-orange?style=flat-square&logo=amazons3&logoColor=white)](cloud_aws/s3_uploader.py)
[![Security](https://img.shields.io/badge/Security-KMS%20SecureString-FF9900?style=flat-square&logo=amazonaws&logoColor=white)](cloud_aws/secure_ingest.py)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=flat-square&logo=docker&logoColor=white)](docker-compose.yml)

🔗 **[Live Executive Dashboard](https://ledgerflow17.vercel.app/)** | 📑 **[DLQ Audit Report](https://ledgerflow17.vercel.app/audit-report)** | ⚡ **[Swagger API Docs](https://ledgerflow17.vercel.app/docs)** | 📦 **[GitHub Repository](https://github.com/Spidey173/LedgerFlow)**

---

## ⚡ At A Glance: Problem, Architecture, Proof & Scope

| Dimension | Specification |
| :--- | :--- |
| **Problem** | Ingesting multi-million-row financial datasets risks foreign-key dependency deadlocks, unhandled corrupt rows crashing pipeline execution, and plaintext credentials leaking in code. |
| **Architecture** | Dynamic in-memory AES-256 decryption via **AWS SSM Parameter Store (KMS SecureString)**, 4-tier topological dependency sorting, an audited **AWS S3 Dead Letter Queue (DLQ)**, and native bulk binary **PostgreSQL COPY streaming** chunked with generators. |
| **Evidence & Benchmarks** | **~42,000 rows/sec** bulk binary COPY streaming (~2.1m for 5.15M+ clean records), **720,000+ quarantined invalid rows** isolated with audit metadata and zero pipeline crashes, verified by **55 automated Pytests**. |
| **Scope & Boundaries** | **Synthetic Data**: 5.86M banking records generated via deterministic Python scripts across 10 relational tables. **Local Benchmark Environment**: Measured locally in containerized PostgreSQL 16 on Docker (Apple M-series, 16GB). **Live UI + Local Backend**: Executive KPI dashboard live on Vercel; AWS S3/Glue lakehouse, PyFlink, and Airflow DAGs run in local container backend. |
| **Verified Test Suite** | **55 / 55 Pytests passing** (41 Data Quality, 7 API Security, 3 Staged Refresh, 4 Live PostgreSQL). |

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

* **Guarantee**: Zero foreign key constraint violations and zero pipeline stalls across 5.86M synthetic records verified in local benchmark test runs. Complete auditability for 720k+ quarantined records on the public audit portal.

---

## 🚀 Quickstart: Reproduce in 30 Seconds

```bash
# 1. Clone repository & setup virtual environment
git clone https://github.com/Spidey173/LedgerFlow.git
cd LedgerFlow
python3 -m venv venv && source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run verified test suite (55 automated Pytests)
pytest -v

# 4. Run pipeline in dependency order (loads data & runs quality checks)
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

- **Enterprise Secure Ingestion (AWS SSM + In-Memory Decrypt)**:
  ```bash
  ./run_all.sh --secure
  ```
  Connects to AWS SSM Parameter Store (`/ledgerflow/zip_password`), decrypts the KMS `SecureString` on the fly, and streams the archive in memory with zero plaintext disk exposure.
- **AWS S3 Cloud Lakehouse Execution**:
  ```bash
  ./run_all.sh --aws
  ```
  Uploads to AWS S3 Bronze (`s3://.../bronze/raw/`), validates to Silver (`s3://.../silver/curated/`), and routes anomalies to S3 DLQ (`s3://.../quarantine/`).
- **Docker Compose Stack**:
  ```bash
  docker-compose up --build -d
  ```
  Spins up PostgreSQL 16 and FastAPI on `http://localhost:8000`.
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
- **Atomic Staged Swaps**: New feeds are ingested into temporary staging tables (`stg_*`). Upon 100% successful validation, an atomic transaction swaps staging tables into production viewports, eliminating zero-row warehouse downtime.
</details>

---

## 📄 License
This project is open-source under the [MIT License](LICENSE).
