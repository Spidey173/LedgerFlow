"""3-run ETL + PostgreSQL shadow-schema COPY benchmark with per-stage timing and markdown output."""

import argparse
import os
import platform
import statistics
import subprocess
import sys
import time
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.load_postgres import (
    build_constraints_and_indexes,
    copy_csv_to_table,
    create_shadow_schema_tables,
    drop_schema_cascade,
    get_connection,
    record_pipeline_run,
    swap_schemas_atomically,
)
from transformation.account_transform import transform_accounts
from transformation.branch_transform import transform_branches
from transformation.card_transaction_transform import transform_card_transactions
from transformation.card_transform import transform_cards
from transformation.customer_transform import transform_customers
from transformation.employee_transform import transform_employees
from transformation.loan_payment_transform import transform_loan_payments
from transformation.loan_transform import transform_loans
from transformation.support_ticket_transform import transform_support_tickets
from transformation.transaction_transform import transform_transactions
from utils.config import (
    ACCOUNTS_BAD,
    ACCOUNTS_CURATED,
    ACCOUNTS_RAW,
    BRANCHES_BAD,
    BRANCHES_CURATED,
    BRANCHES_RAW,
    CARD_TRANSACTIONS_BAD,
    CARD_TRANSACTIONS_CHUNKSIZE,
    CARD_TRANSACTIONS_CURATED,
    CARD_TRANSACTIONS_RAW,
    CARDS_BAD,
    CARDS_CURATED,
    CARDS_RAW,
    CUSTOMERS_BAD,
    CUSTOMERS_CURATED,
    CUSTOMERS_RAW,
    DB_SCHEMA,
    EMPLOYEES_BAD,
    EMPLOYEES_CURATED,
    EMPLOYEES_RAW,
    LOAN_PAYMENTS_BAD,
    LOAN_PAYMENTS_CHUNKSIZE,
    LOAN_PAYMENTS_CURATED,
    LOAN_PAYMENTS_RAW,
    LOANS_BAD,
    LOANS_CURATED,
    LOANS_RAW,
    SUPPORT_TICKETS_BAD,
    SUPPORT_TICKETS_CURATED,
    SUPPORT_TICKETS_RAW,
    TRANSACTIONS_BAD,
    TRANSACTIONS_CHUNKSIZE,
    TRANSACTIONS_CURATED,
    TRANSACTIONS_RAW,
)
from utils.pipeline_runner import _apply_cross_chunk_duplicate_check, _normalize_pk_series
from validation.account_validation import validate_accounts
from validation.branch_validation import validate_branches
from validation.card_transaction_validation import validate_card_transactions
from validation.card_validation import validate_cards
from validation.customer_validation import validate_customers
from validation.employee_validation import validate_employees
from validation.loan_payment_validation import validate_loan_payments
from validation.loan_validation import validate_loans
from validation.support_ticket_validation import validate_support_tickets
from validation.transaction_validation import validate_transactions

ENTITY_SPECS: List[
    Tuple[
        str,
        str,
        str,
        str,
        Callable,
        Callable,
        Sequence[Tuple[str, str]],
        Optional[Dict[str, type]],
        Optional[int],
        Optional[str],
    ]
] = [
    ("branches", BRANCHES_RAW, BRANCHES_CURATED, BRANCHES_BAD, validate_branches, transform_branches, (), None, None, None),
    (
        "employees",
        EMPLOYEES_RAW,
        EMPLOYEES_CURATED,
        EMPLOYEES_BAD,
        validate_employees,
        transform_employees,
        ((BRANCHES_CURATED, "branch_id"),),
        {"salary": str},
        None,
        None,
    ),
    (
        "customers",
        CUSTOMERS_RAW,
        CUSTOMERS_CURATED,
        CUSTOMERS_BAD,
        validate_customers,
        transform_customers,
        (),
        {"annual_income": str},
        None,
        None,
    ),
    (
        "accounts",
        ACCOUNTS_RAW,
        ACCOUNTS_CURATED,
        ACCOUNTS_BAD,
        validate_accounts,
        transform_accounts,
        ((CUSTOMERS_CURATED, "customer_id"), (BRANCHES_CURATED, "branch_id")),
        {"balance": str},
        None,
        None,
    ),
    (
        "transactions",
        TRANSACTIONS_RAW,
        TRANSACTIONS_CURATED,
        TRANSACTIONS_BAD,
        validate_transactions,
        transform_transactions,
        ((ACCOUNTS_CURATED, "account_id"),),
        {"amount": str},
        TRANSACTIONS_CHUNKSIZE,
        "transaction_id",
    ),
    (
        "loans",
        LOANS_RAW,
        LOANS_CURATED,
        LOANS_BAD,
        validate_loans,
        transform_loans,
        ((CUSTOMERS_CURATED, "customer_id"), (BRANCHES_CURATED, "branch_id")),
        {"loan_amount": str, "interest_rate": str},
        None,
        None,
    ),
    (
        "loan_payments",
        LOAN_PAYMENTS_RAW,
        LOAN_PAYMENTS_CURATED,
        LOAN_PAYMENTS_BAD,
        validate_loan_payments,
        transform_loan_payments,
        ((LOANS_CURATED, "loan_id"),),
        {"amount_paid": str, "principal_component": str, "interest_component": str},
        LOAN_PAYMENTS_CHUNKSIZE,
        "payment_id",
    ),
    (
        "cards",
        CARDS_RAW,
        CARDS_CURATED,
        CARDS_BAD,
        validate_cards,
        transform_cards,
        ((CUSTOMERS_CURATED, "customer_id"), (ACCOUNTS_CURATED, "account_id")),
        {"credit_limit": str},
        None,
        None,
    ),
    (
        "card_transactions",
        CARD_TRANSACTIONS_RAW,
        CARD_TRANSACTIONS_CURATED,
        CARD_TRANSACTIONS_BAD,
        validate_card_transactions,
        transform_card_transactions,
        ((CARDS_CURATED, "card_id"),),
        {"amount": str},
        CARD_TRANSACTIONS_CHUNKSIZE,
        "card_txn_id",
    ),
    (
        "support_tickets",
        SUPPORT_TICKETS_RAW,
        SUPPORT_TICKETS_CURATED,
        SUPPORT_TICKETS_BAD,
        validate_support_tickets,
        transform_support_tickets,
        ((CUSTOMERS_CURATED, "customer_id"),),
        None,
        None,
        None,
    ),
]


def _get_machine_info() -> Dict[str, str]:
    cpu = platform.processor() or platform.machine()
    ram_gb = "unknown"
    if sys.platform == "darwin":
        try:
            brand = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
            if brand:
                cpu = brand
            mem_bytes = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
            ram_gb = f"{round(mem_bytes / (1024 ** 3))} GB"
        except Exception:
            pass
    elif os.path.exists("/proc/meminfo"):
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        ram_gb = f"{round(kb / (1024 ** 2))} GB"
                        break
        except Exception:
            pass

    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": f"{cpu} ({os.cpu_count()} logical cores)",
        "ram": ram_gb,
        "python": platform.python_version(),
    }


def _get_postgres_version() -> str:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SHOW server_version;")
            ver = cur.fetchone()[0]
        return f"PostgreSQL {ver}"
    finally:
        conn.close()


def _run_etl_timed() -> Dict[str, float]:
    read_s = 0.0
    validate_s = 0.0
    write_s = 0.0
    raw_rows = 0
    curated_rows = 0
    bad_rows = 0

    for _table, raw_path, cur_path, bad_path, val_fn, tr_fn, refs, dtype, chunksize, pk_col in ENTITY_SPECS:
        t0 = time.perf_counter()
        id_sets = []
        for ref_path, col in refs:
            ref_df = pd.read_csv(ref_path, usecols=[col])
            id_sets.append(set(ref_df[col].astype(int)))
        read_s += time.perf_counter() - t0

        os.makedirs(os.path.dirname(cur_path), exist_ok=True)
        os.makedirs(os.path.dirname(bad_path), exist_ok=True)

        if chunksize is None:
            t0 = time.perf_counter()
            df_raw = pd.read_csv(raw_path, dtype=dtype)
            read_s += time.perf_counter() - t0
            raw_rows += len(df_raw)

            t0 = time.perf_counter()
            good_df, bad_df = val_fn(df_raw, *id_sets)
            clean_df = tr_fn(good_df)
            validate_s += time.perf_counter() - t0

            curated_rows += len(clean_df)
            bad_rows += len(bad_df)

            t0 = time.perf_counter()
            clean_df.to_csv(cur_path, index=False)
            bad_df.to_csv(bad_path, index=False)
            write_s += time.perf_counter() - t0
        else:
            first_good = True
            first_bad = True
            seen_pks: Set[str] = set()
            reader = pd.read_csv(raw_path, chunksize=chunksize, dtype=dtype)
            while True:
                t0 = time.perf_counter()
                try:
                    chunk = next(reader)
                except StopIteration:
                    read_s += time.perf_counter() - t0
                    break
                read_s += time.perf_counter() - t0
                raw_rows += len(chunk)

                t0 = time.perf_counter()
                if pk_col:
                    chunk, cross_bad = _apply_cross_chunk_duplicate_check(chunk, pk_col, seen_pks)
                else:
                    cross_bad = pd.DataFrame()
                good_chunk, bad_chunk = val_fn(chunk, *id_sets)
                if not cross_bad.empty:
                    for col in bad_chunk.columns:
                        if col not in cross_bad.columns:
                            cross_bad[col] = None
                    for col in cross_bad.columns:
                        if col not in bad_chunk.columns:
                            bad_chunk[col] = None
                    bad_chunk = pd.concat([cross_bad, bad_chunk], ignore_index=True)
                if pk_col and not good_chunk.empty and pk_col in good_chunk.columns:
                    seen_pks.update(_normalize_pk_series(good_chunk[pk_col]).tolist())
                clean_chunk = tr_fn(good_chunk)
                validate_s += time.perf_counter() - t0

                curated_rows += len(clean_chunk)
                bad_rows += len(bad_chunk)

                t0 = time.perf_counter()
                if not clean_chunk.empty:
                    clean_chunk.to_csv(cur_path, mode="w" if first_good else "a", index=False, header=first_good)
                    first_good = False
                if not bad_chunk.empty:
                    bad_chunk.to_csv(bad_path, mode="w" if first_bad else "a", index=False, header=first_bad)
                    first_bad = False
                write_s += time.perf_counter() - t0

    return {
        "read_s": read_s,
        "validate_s": validate_s,
        "write_s": write_s,
        "raw_rows": raw_rows,
        "curated_rows": curated_rows,
        "bad_rows": bad_rows,
    }


def _run_copy_timed(curated_rows: int) -> Dict[str, float]:
    tables = [spec[0] for spec in ENTITY_SPECS]
    load_plan = [(spec[0], spec[2]) for spec in ENTITY_SPECS]
    live_schema = os.getenv("DB_SCHEMA") or DB_SCHEMA
    build_schema = f"{live_schema}_build"
    old_schema = f"{live_schema}_old"

    conn = get_connection()
    conn.autocommit = False
    cur = conn.cursor()
    try:
        drop_schema_cascade(cur, old_schema)
        create_shadow_schema_tables(cur, build_schema, tables)

        t0 = time.perf_counter()
        for table, path in load_plan:
            copy_csv_to_table(cur, f"{build_schema}.{table}", path)
        copy_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        build_constraints_and_indexes(cur, build_schema, tables)
        conn.commit()
        constraints_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        swap_schemas_atomically(cur, live_schema, build_schema, old_schema)
        record_pipeline_run(cur, curated_rows)
        conn.commit()
        swap_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        drop_schema_cascade(cur, old_schema)
        conn.commit()
        cleanup_s = time.perf_counter() - t0
    except Exception:
        conn.rollback()
        try:
            drop_schema_cascade(cur, build_schema)
            conn.commit()
        except Exception:
            conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return {
        "copy_s": copy_s,
        "constraints_s": constraints_s,
        "swap_s": swap_s,
        "cleanup_s": cleanup_s,
    }


def run_benchmark(runs: int = 3) -> str:
    machine = _get_machine_info()
    pg_version = _get_postgres_version()

    results = []
    for _ in range(runs):
        etl = _run_etl_timed()
        db = _run_copy_timed(int(etl["curated_rows"]))
        db_total_s = db["copy_s"] + db["constraints_s"] + db["swap_s"] + db["cleanup_s"]
        total_s = etl["read_s"] + etl["validate_s"] + etl["write_s"] + db_total_s
        results.append(
            {
                **etl,
                **db,
                "db_total_s": db_total_s,
                "total_s": total_s,
                "copy_rows_per_sec": etl["curated_rows"] / db["copy_s"],
                "e2e_rows_per_sec": etl["raw_rows"] / total_s,
            }
        )

    med = {
        k: statistics.median([r[k] for r in results])
        for k in [
            "read_s",
            "validate_s",
            "write_s",
            "copy_s",
            "constraints_s",
            "swap_s",
            "cleanup_s",
            "db_total_s",
            "total_s",
            "copy_rows_per_sec",
            "e2e_rows_per_sec",
        ]
    }
    sample = results[0]

    lines = [
        f"**Command:** `python3 scripts/benchmark.py --runs {runs}`",
        "",
        f"- **Machine:** {machine['os']}, {machine['cpu']}, {machine['ram']} RAM, Python {machine['python']}",
        f"- **Database:** {pg_version} (shadow-schema bulk `COPY` -> post-load PK/indexes/FK `NOT VALID`+`VALIDATE`+`ANALYZE` -> `ALTER SCHEMA RENAME` swap)",
        f"- **Dataset:** {int(sample['raw_rows']):,} raw rows -> {int(sample['curated_rows']):,} curated rows + {int(sample['bad_rows']):,} DLQ rows",
        "",
        "| Run | Read (s) | Validate + Transform (s) | Write CSV (s) | COPY into build schema (s) | PK + Indexes + FK Validate + ANALYZE (s) | Schema Swap (s) | Old Schema Drop (s) | DB Load Subtotal (s) | End-to-End Total (s) | COPY Rate (rows/s) | End-to-End (rows/s) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for idx, r in enumerate(results, start=1):
        lines.append(
            f"| Run {idx} | {r['read_s']:.2f} | {r['validate_s']:.2f} | {r['write_s']:.2f} | "
            f"{r['copy_s']:.2f} | {r['constraints_s']:.2f} | {r['swap_s']:.4f} | {r['cleanup_s']:.2f} | "
            f"{r['db_total_s']:.2f} | {r['total_s']:.2f} | "
            f"{int(round(r['copy_rows_per_sec'])):,} | {int(round(r['e2e_rows_per_sec'])):,} |"
        )
    lines.append(
        f"| **Median** | **{med['read_s']:.2f}** | **{med['validate_s']:.2f}** | **{med['write_s']:.2f}** | "
        f"**{med['copy_s']:.2f}** | **{med['constraints_s']:.2f}** | **{med['swap_s']:.4f}** | **{med['cleanup_s']:.2f}** | "
        f"**{med['db_total_s']:.2f}** | **{med['total_s']:.2f}** | "
        f"**{int(round(med['copy_rows_per_sec'])):,}** | **{int(round(med['e2e_rows_per_sec'])):,}** |"
    )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark LedgerFlow ETL and shadow-schema PostgreSQL COPY load.")
    parser.add_argument("--runs", type=int, default=3, help="Number of benchmark iterations (default: 3).")
    args = parser.parse_args()
    print(run_benchmark(runs=args.runs))
