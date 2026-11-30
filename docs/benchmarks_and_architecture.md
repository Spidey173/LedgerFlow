# Architecture, Benchmarks, Fault Injection & Limitations

This document holds the deeper technical details referenced from [README.md](../README.md).

## Non-Blocking Shadow-Schema Load

`scripts/load_postgres.py` avoids locking live readers during full refreshes:

1. Acquires a PostgreSQL session advisory lock (`pg_try_advisory_lock`) to serialize concurrent loaders.
2. Creates all 10 tables in a fresh shadow schema (`warehouse_build`) without PKs, secondary indexes, or foreign keys.
3. Bulk-loads curated CSVs directly via `COPY` into `warehouse_build.*` (no `stg_*` to live `INSERT SELECT`).
4. Builds PKs (10), secondary indexes (16), and foreign keys (11, added `NOT VALID` then `VALIDATE CONSTRAINT`), and runs `ANALYZE` on `warehouse_build`.
5. Optionally materializes analytical marts (`customer_360`, `monthly_customer_summary`, `monthly_branch_summary`) inside `warehouse_build` when `--analytics` is passed.
6. Atomically swaps schemas inside one short transaction (`ALTER SCHEMA warehouse RENAME TO warehouse_old; ALTER SCHEMA warehouse_build RENAME TO warehouse;`) and records lineage in `public.pipeline_runs`.
7. Drops `warehouse_old` after commit.

Application connections in `utils/db.py` execute `SET search_path TO warehouse, public;` post-connect so queries resolve to the active `warehouse` schema and remain compatible with pooled PostgreSQL hosts (Neon, Supabase PgBouncer). Live concurrent-reader behavior is verified by `tests/test_postgres_integration.py::test_real_postgres_non_blocking_concurrent_readers` (readers continue receiving the previous snapshot during a load and are never blocked for more than 1.0s).

## 3-Run Benchmark (`5,868,950` Rows)

**Command:** `python3 scripts/benchmark.py --runs 3`

- **Machine:** Darwin 27.2.0 (arm64), Apple M1 (8 logical cores), 8 GB RAM, Python 3.14.6
- **Database:** PostgreSQL 16.15 (shadow-schema bulk `COPY` -> post-load constraints + `ANALYZE` -> `ALTER SCHEMA RENAME` swap)
- **Dataset:** `5,868,950` raw rows -> `5,399,434` curated rows + `469,516` DLQ rows

| Run | Read (s) | Validate + Transform (s) | Write CSV (s) | COPY into build schema (s) | PK + Indexes + FK Validate + ANALYZE (s) | Schema Swap (s) | Old Schema Drop (s) | DB Load Subtotal (s) | End-to-End Total (s) | COPY Rate (rows/s) | End-to-End (rows/s) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Run 1 | 3.86 | 45.56 | 8.28 | 7.87 | 8.41 | 0.1311 | 0.00 | 16.41 | 74.11 | 686,480 | 79,193 |
| Run 2 | 3.71 | 43.10 | 7.70 | 8.17 | 10.25 | 0.2706 | 1.14 | 19.84 | 74.36 | 660,524 | 78,930 |
| Run 3 | 3.70 | 42.01 | 7.55 | 7.15 | 8.65 | 0.2508 | 1.15 | 17.20 | 70.46 | 754,660 | 83,295 |
| **Median** | **3.71** | **43.10** | **7.70** | **7.87** | **8.65** | **0.2508** | **1.14** | **17.20** | **74.11** | **686,480** | **79,193** |

Compared to the prior `stg_*` -> `DELETE`/`INSERT SELECT` + `VACUUM ANALYZE` baseline (`146.59s` median end-to-end / `107.20s` DB load), the shadow-schema swap reduces DB load time by ~6.2x and end-to-end time by ~2x while keeping readers unblocked.

## Deterministic Fault-Injection Generator

Generated via `python3 scripts/generate_synthetic_data.py --scale 5868950 --seed 42` and verified with `python3 scripts/run_pipeline.py`:

- **By-construction rates:** The ~8% fault rate and ~92% clean pass rate are by construction (`_allocate_fault_counts()` allocates `round(total_rows * 0.08)` malformed rows per table and leaves the remaining ~92% clean so recall and false-positive rate can be measured deterministically).
- **Cross-chunk duplicates:** For chunked tables (`transactions` at 250k, `loan_payments` at 200k, `card_transactions` at 300k), the generator injects `cross_chunk_duplicate_id` rows spanning chunk boundaries and records them in `fault_manifest.json`.
- **Recall verification:** `tests/test_fault_injection.py` asserts `injected == caught` for every fault rule (including `cross_chunk_duplicate_id`) with 0 false positives.

## Testing, Linting & Optional Configuration

```bash
make lint          # ruff check .
pytest -v tests/   # Runs unit suite locally; live Postgres integration tests run when DB is reachable
```

CI ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs `ruff check .` and unit tests on Python 3.11 and 3.12, plus a dedicated PostgreSQL 16 service job running `tests/test_postgres_integration.py` with 0 skips. See [.env.example](../.env.example) for optional CORS (`ALLOWED_ORIGINS`), demo fallback (`DEMO_MODE`), and AWS S3/SSM variables.

## Known Limitations

- **Full Reload via Shadow Schema:** `scripts/load_postgres.py` rebuilds all 10 tables in `warehouse_build` and swaps via `ALTER SCHEMA ... RENAME` (readers are not blocked and no `VACUUM` is needed, though full-table rebuild requires ~2x temporary disk space during the load).
- **Within-Chunk vs. Cross-Chunk Duplicate PK Semantics:** Within a single chunk (and for non-chunked tables), duplicate primary keys are quarantined using `keep=False` (all copies rejected to DLQ). Across chunks in streaming tables (`transactions`, `loan_payments`, `card_transactions`), `run_entity_pipeline` uses keep-first semantics because chunk *N* is written to curated CSV before chunk *N+1* is read: the first clean occurrence stays in curated and later occurrences are quarantined under `Primary Key Constraint`.
- **No Incremental Upserts / CDC:** Watermark-based delta merges (`INSERT ... ON CONFLICT`) and declarative partition swapping are not implemented.
- **No Schema Migrations:** `sql/schema/create_tables.sql` uses `DROP TABLE ... CASCADE` + `CREATE TABLE` with no migration tool (Alembic/Flyway).
- **No Monitoring Stack:** Beyond structured logs (`logs/`), `public.pipeline_runs`, `/health`, and `/health/ready`, there are no Prometheus metrics or alerting hooks.

## Local-Only / Reference Components

- **Airflow DAG (`dags/banking_pipeline_dag.py`):** Reference DAG definition only; not provisioned by `docker-compose.yml`.
- **Local S3 ETL Simulation (`cloud_aws/glue_banking_etl.py`):** Local `pandas` + `boto3` reference script across 5 core entities; does not use PySpark or AWS Glue runtime.
- **Local Stream Simulation (`cloud_aws/flink_transaction_processor.py`):** Local Python threshold anomaly simulation; does not connect to Apache Flink.
- **Encrypted ZIP Ingestion (`cloud_aws/secure_ingest.py`):** Packages `branches.csv` and `customers.csv` into an AES-256 ZIP, uploads to S3, and decrypts in memory via AWS SSM `SecureString`.
