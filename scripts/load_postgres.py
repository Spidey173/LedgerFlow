"""Blue-green shadow-schema PostgreSQL bulk loader.

Builds all 10 warehouse tables without constraints in a fresh shadow schema
(e.g. ``warehouse_build``), bulk-loads curated CSVs directly via ``COPY``,
creates primary keys, secondary indexes, and foreign keys (``NOT VALID``
followed by ``VALIDATE CONSTRAINT``) afterwards, runs ``ANALYZE``, and
atomically swaps the shadow schema into the active serving schema
(``warehouse``) via ``ALTER SCHEMA ... RENAME`` inside one short transaction.
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from psycopg2 import sql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import (
    ACCOUNTS_CURATED,
    BRANCHES_CURATED,
    CARD_TRANSACTIONS_CURATED,
    CARDS_CURATED,
    CUSTOMERS_CURATED,
    DB_SCHEMA,
    EMPLOYEES_CURATED,
    LOAN_PAYMENTS_CURATED,
    LOANS_CURATED,
    SUPPORT_TICKETS_CURATED,
    TRANSACTIONS_CURATED,
    validate_db_credentials,
)
from utils.db import create_pg_connection
from utils.logger import get_logger

logger = get_logger("db_loader")

ADVISORY_LOCK_ID = 482910471

# Bare table definitions (no PKs, no secondary indexes, no FKs) for fast bulk COPY
TABLE_COLUMN_DDL: Dict[str, str] = {
    "branches": """
        branch_id INT NOT NULL,
        branch_name VARCHAR(150) NOT NULL,
        city VARCHAR(100) NOT NULL,
        state VARCHAR(100) NOT NULL,
        opened_date DATE,
        ifsc_code VARCHAR(30) NOT NULL
    """,
    "employees": """
        employee_id INT NOT NULL,
        name VARCHAR(150) NOT NULL,
        branch_id INT NOT NULL,
        role VARCHAR(100) NOT NULL,
        hire_date DATE,
        salary NUMERIC(12, 2) NOT NULL CHECK (salary > 0)
    """,
    "customers": """
        customer_id INT NOT NULL,
        name VARCHAR(150) NOT NULL,
        gender VARCHAR(20),
        date_of_birth DATE,
        city VARCHAR(100),
        state VARCHAR(100),
        phone VARCHAR(30),
        email VARCHAR(150) NOT NULL,
        occupation VARCHAR(100),
        annual_income NUMERIC(15, 2) CHECK (annual_income > 0),
        join_date DATE,
        credit_score INT CHECK (credit_score BETWEEN 300 AND 850)
    """,
    "accounts": """
        account_id INT NOT NULL,
        customer_id INT NOT NULL,
        branch_id INT NOT NULL,
        account_type VARCHAR(50) NOT NULL,
        balance NUMERIC(15, 2) NOT NULL CHECK (balance >= 0),
        open_date DATE,
        status VARCHAR(30) NOT NULL
    """,
    "transactions": """
        transaction_id INT NOT NULL,
        account_id INT NOT NULL,
        txn_date DATE NOT NULL,
        txn_type VARCHAR(50) NOT NULL,
        amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0),
        channel VARCHAR(50),
        merchant_category VARCHAR(100)
    """,
    "loans": """
        loan_id INT NOT NULL,
        customer_id INT NOT NULL,
        branch_id INT NOT NULL,
        loan_type VARCHAR(50) NOT NULL,
        loan_amount NUMERIC(15, 2) NOT NULL CHECK (loan_amount > 0),
        interest_rate NUMERIC(5, 2) NOT NULL,
        term_months INT NOT NULL CHECK (term_months > 0),
        start_date DATE NOT NULL,
        status VARCHAR(30) NOT NULL
    """,
    "loan_payments": """
        payment_id INT NOT NULL,
        loan_id INT NOT NULL,
        payment_date DATE NOT NULL,
        amount_paid NUMERIC(15, 2) NOT NULL CHECK (amount_paid > 0),
        principal_component NUMERIC(15, 2) NOT NULL,
        interest_component NUMERIC(15, 2) NOT NULL,
        late_payment_flag SMALLINT NOT NULL CHECK (late_payment_flag IN (0, 1))
    """,
    "cards": """
        card_id INT NOT NULL,
        customer_id INT NOT NULL,
        account_id INT NOT NULL,
        card_type VARCHAR(50) NOT NULL,
        issue_date DATE NOT NULL,
        expiry_date DATE NOT NULL,
        credit_limit NUMERIC(15, 2) NOT NULL DEFAULT 0 CHECK (credit_limit >= 0),
        status VARCHAR(30) NOT NULL
    """,
    "card_transactions": """
        card_txn_id INT NOT NULL,
        card_id INT NOT NULL,
        txn_date DATE NOT NULL,
        merchant_category VARCHAR(100) NOT NULL,
        amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0),
        is_fraud SMALLINT NOT NULL CHECK (is_fraud IN (0, 1))
    """,
    "support_tickets": """
        ticket_id INT NOT NULL,
        customer_id INT NOT NULL,
        issue_type VARCHAR(100) NOT NULL,
        date_opened DATE NOT NULL,
        date_resolved DATE,
        status VARCHAR(30) NOT NULL,
        satisfaction_score INT CHECK (satisfaction_score BETWEEN 1 AND 5)
    """,
}

TABLE_PRIMARY_KEYS: Dict[str, str] = {
    "branches": "branch_id",
    "employees": "employee_id",
    "customers": "customer_id",
    "accounts": "account_id",
    "transactions": "transaction_id",
    "loans": "loan_id",
    "loan_payments": "payment_id",
    "cards": "card_id",
    "card_transactions": "card_txn_id",
    "support_tickets": "ticket_id",
}

SECONDARY_INDEXES: List[Tuple[str, str, str]] = [
    ("idx_accounts_customer_id", "accounts", "customer_id"),
    ("idx_accounts_branch_id", "accounts", "branch_id"),
    ("idx_transactions_account_id", "transactions", "account_id"),
    ("idx_transactions_txn_date", "transactions", "txn_date"),
    ("idx_loans_customer_id", "loans", "customer_id"),
    ("idx_loans_branch_id", "loans", "branch_id"),
    ("idx_loan_payments_loan_id", "loan_payments", "loan_id"),
    ("idx_cards_customer_id", "cards", "customer_id"),
    ("idx_cards_account_id", "cards", "account_id"),
    ("idx_card_txns_card_id", "card_transactions", "card_id"),
    ("idx_card_txns_txn_date", "card_transactions", "txn_date"),
    ("idx_employees_branch_id", "employees", "branch_id"),
    ("idx_tickets_customer_id", "support_tickets", "customer_id"),
    ("idx_loans_status", "loans", "status"),
    ("idx_cards_status", "cards", "status"),
    ("idx_card_txns_fraud", "card_transactions", "is_fraud"),
]

# (constraint_name, child_table, child_col, parent_table, parent_col)
FOREIGN_KEYS: List[Tuple[str, str, str, str, str]] = [
    ("fk_employees_branch", "employees", "branch_id", "branches", "branch_id"),
    ("fk_accounts_customer", "accounts", "customer_id", "customers", "customer_id"),
    ("fk_accounts_branch", "accounts", "branch_id", "branches", "branch_id"),
    ("fk_transactions_account", "transactions", "account_id", "accounts", "account_id"),
    ("fk_loans_customer", "loans", "customer_id", "customers", "customer_id"),
    ("fk_loans_branch", "loans", "branch_id", "branches", "branch_id"),
    ("fk_loan_payments_loan", "loan_payments", "loan_id", "loans", "loan_id"),
    ("fk_cards_customer", "cards", "customer_id", "customers", "customer_id"),
    ("fk_cards_account", "cards", "account_id", "accounts", "account_id"),
    ("fk_card_txns_card", "card_transactions", "card_id", "cards", "card_id"),
    ("fk_support_tickets_customer", "support_tickets", "customer_id", "customers", "customer_id"),
]


def get_connection():
    validate_db_credentials(raise_on_missing=True)
    return create_pg_connection(raise_on_missing=False)


def copy_csv_to_table(cursor, table_name: str, csv_path: str) -> None:
    logger.info(f"Loading {csv_path} into '{table_name}' via COPY...")
    start = datetime.now()
    with open(csv_path, "r", encoding="utf-8") as f:
        header = f.readline().strip()
        f.seek(0)
        table_ident = sql.SQL(".").join(sql.Identifier(part) for part in table_name.split("."))
        col_idents = sql.SQL(", ").join(sql.Identifier(col.strip()) for col in header.split(","))
        copy_sql = sql.SQL("COPY {} ({}) FROM STDIN WITH CSV HEADER").format(table_ident, col_idents)
        cursor.copy_expert(copy_sql, f)
    elapsed = round((datetime.now() - start).total_seconds(), 2)
    logger.info(f"Loaded '{table_name}' in {elapsed}s.")


def create_shadow_schema_tables(cursor, schema_name: str, tables: Sequence[str]) -> None:
    """Create a fresh shadow schema with bare tables (no PKs, indexes, or FKs)."""
    schema_ident = sql.Identifier(schema_name)
    cursor.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE;").format(schema_ident))
    cursor.execute(sql.SQL("CREATE SCHEMA {};").format(schema_ident))
    for table in tables:
        ddl = TABLE_COLUMN_DDL[table]
        cursor.execute(
            sql.SQL("CREATE TABLE {}.{} ({});").format(
                schema_ident,
                sql.Identifier(table),
                sql.SQL(ddl),
            )
        )


def build_constraints_and_indexes(cursor, schema_name: str, tables: Sequence[str]) -> None:
    """Add PKs, secondary indexes, FKs (NOT VALID then VALIDATE), and ANALYZE on shadow schema."""
    table_set = set(tables)
    schema_ident = sql.Identifier(schema_name)

    # 1. Primary keys (sort-based bulk B-tree build)
    for table in tables:
        pk_col = TABLE_PRIMARY_KEYS[table]
        cursor.execute(
            sql.SQL("ALTER TABLE {}.{} ADD PRIMARY KEY ({});").format(
                schema_ident,
                sql.Identifier(table),
                sql.Identifier(pk_col),
            )
        )

    # 2. Secondary indexes (sort-based bulk B-tree build)
    for idx_name, table, col in SECONDARY_INDEXES:
        if table in table_set:
            cursor.execute(
                sql.SQL("CREATE INDEX {} ON {}.{} ({});").format(
                    sql.Identifier(idx_name),
                    schema_ident,
                    sql.Identifier(table),
                    sql.Identifier(col),
                )
            )

    # 3. Foreign keys: add NOT VALID then VALIDATE CONSTRAINT (set-based scan)
    for fk_name, child, child_col, parent, parent_col in FOREIGN_KEYS:
        if child in table_set and parent in table_set:
            cursor.execute(
                sql.SQL(
                    "ALTER TABLE {}.{} "
                    "ADD CONSTRAINT {} FOREIGN KEY ({}) "
                    "REFERENCES {}.{}({}) ON DELETE RESTRICT NOT VALID;"
                ).format(
                    schema_ident,
                    sql.Identifier(child),
                    sql.Identifier(fk_name),
                    sql.Identifier(child_col),
                    schema_ident,
                    sql.Identifier(parent),
                    sql.Identifier(parent_col),
                )
            )
            cursor.execute(
                sql.SQL("ALTER TABLE {}.{} VALIDATE CONSTRAINT {};").format(
                    schema_ident,
                    sql.Identifier(child),
                    sql.Identifier(fk_name),
                )
            )

    # 4. Refresh planner statistics before swap
    for table in tables:
        cursor.execute(
            sql.SQL("ANALYZE {}.{};").format(schema_ident, sql.Identifier(table))
        )


def swap_schemas_atomically(cursor, live_schema: str, build_schema: str, old_schema: str) -> None:
    """
    Swap ``build_schema`` into ``live_schema`` inside one short transaction.
    If ``live_schema`` already exists, rename it to ``old_schema`` first.
    """
    cursor.execute(
        "SELECT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = %s);",
        (live_schema,),
    )
    live_exists = cursor.fetchone()[0]
    if live_exists:
        cursor.execute(
            sql.SQL("ALTER SCHEMA {} RENAME TO {};").format(
                sql.Identifier(live_schema),
                sql.Identifier(old_schema),
            )
        )
    cursor.execute(
        sql.SQL("ALTER SCHEMA {} RENAME TO {};").format(
            sql.Identifier(build_schema),
            sql.Identifier(live_schema),
        )
    )


def drop_schema_cascade(cursor, schema_name: str) -> None:
    """Drop a schema and all its objects if it exists."""
    cursor.execute(
        sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE;").format(sql.Identifier(schema_name))
    )


def get_git_sha() -> str:
    """Return current short git SHA from GIT_SHA env var or repository HEAD."""
    env_sha = os.getenv("GIT_SHA", "").strip()
    if env_sha:
        return env_sha[:40]
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()[:40]
    except Exception:
        return "unknown"


def record_pipeline_run(cursor, dataset_size: int) -> None:
    """Persist loader run metadata (timestamp, loaded row count, git SHA) in public.pipeline_runs."""
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS public.pipeline_runs (
            run_id SERIAL PRIMARY KEY,
            run_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            dataset_size BIGINT NOT NULL,
            git_sha VARCHAR(40)
        );
        """
    )
    cursor.execute(
        "INSERT INTO public.pipeline_runs (dataset_size, git_sha) VALUES (%s, %s);",
        (dataset_size, get_git_sha()),
    )


def _materialize_analytics_in_schema(cursor, target_schema: str) -> None:
    """Execute sql/analytics/create_analytics_tables.sql inside target_schema."""
    sql_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "sql",
        "analytics",
        "create_analytics_tables.sql",
    )
    if not os.path.exists(sql_path):
        raise FileNotFoundError(f"Analytics SQL not found at {sql_path}")
    with open(sql_path, "r", encoding="utf-8") as f:
        sql_text = f.read()
    cursor.execute(
        sql.SQL("SET LOCAL search_path TO {}, public;").format(sql.Identifier(target_schema))
    )
    cursor.execute(sql_text)


def load_all_curated_data(
    live_schema: Optional[str] = None,
    analytics: bool = False,
    staged: bool = True,  # kept for backwards-compatible call signatures
    use_truncate: bool = False,  # ignored; schema-swap never truncates live tables
    vacuum_analyze: bool = True,  # ignored; fresh tables have zero dead tuples
) -> None:
    """
    Non-blocking Blue-Green Shadow-Schema Warehouse Refresh:
    1. Validates presence of all 10 curated CSVs before touching PostgreSQL.
    2. Acquires session-level advisory lock to serialize concurrent refreshes.
    3. Builds all 10 tables without constraints in ``{live_schema}_build``.
    4. Bulk-COPYs CSVs directly into ``{live_schema}_build.*`` (no stg -> live INSERT SELECT).
    5. Builds PKs, secondary indexes, FKs (NOT VALID then VALIDATE), and ANALYZE in ``{live_schema}_build``.
    6. Optionally materializes analytical marts inside ``{live_schema}_build`` before swap.
    7. Atomically swaps schemas via ``ALTER SCHEMA ... RENAME`` and records ``public.pipeline_runs``
       inside one short transaction (millisecond metadata lock; concurrent readers are never blocked).
    8. Drops ``{live_schema}_old`` after the swap commits.
    """
    schema = live_schema or os.getenv("DB_SCHEMA") or DB_SCHEMA
    build_schema = f"{schema}_build"
    old_schema = f"{schema}_old"

    load_plan = [
        ("branches", BRANCHES_CURATED),
        ("employees", EMPLOYEES_CURATED),
        ("customers", CUSTOMERS_CURATED),
        ("accounts", ACCOUNTS_CURATED),
        ("transactions", TRANSACTIONS_CURATED),
        ("loans", LOANS_CURATED),
        ("loan_payments", LOAN_PAYMENTS_CURATED),
        ("cards", CARDS_CURATED),
        ("card_transactions", CARD_TRANSACTIONS_CURATED),
        ("support_tickets", SUPPORT_TICKETS_CURATED),
    ]
    tables = [t[0] for t in load_plan]

    for table, path in load_plan:
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Curated file {path} for table '{table}' not found. "
                "Aborting load to protect warehouse integrity."
            )

    logger.info(f"Connecting to PostgreSQL warehouse (target schema: '{schema}')...")
    conn = get_connection()
    conn.autocommit = False
    cursor = None

    try:
        cursor = conn.cursor()
        logger.info("Acquiring database refresh session advisory lock...")
        cursor.execute("SELECT pg_try_advisory_lock(%s);", (ADVISORY_LOCK_ID,))
        acquired = cursor.fetchone()[0]
        if not acquired:
            raise RuntimeError(
                "Another pipeline refresh operation is currently in progress. "
                "Aborting to avoid concurrent data corruption."
            )

        # Clean any leftover old schema before starting build
        drop_schema_cascade(cursor, old_schema)

        # Phase 1: Create bare tables in build_schema and bulk COPY directly into them
        logger.info(f"Building shadow schema '{build_schema}' (no constraints) and bulk-loading CSVs...")
        create_shadow_schema_tables(cursor, build_schema, tables)

        loaded_counts: Dict[str, int] = {}
        for table, path in load_plan:
            copy_csv_to_table(cursor, f"{build_schema}.{table}", path)
            cursor.execute(
                sql.SQL("SELECT COUNT(*) FROM {}.{};").format(
                    sql.Identifier(build_schema), sql.Identifier(table)
                )
            )
            loaded_counts[table] = cursor.fetchone()[0]

        logger.info("Shadow schema COPY verification complete:")
        for table, count in loaded_counts.items():
            logger.info(f"  • {build_schema}.{table:<18}: {count:,} rows")
            if count == 0 and os.path.getsize(dict(load_plan)[table]) > 50:
                raise ValueError(f"Shadow table '{build_schema}.{table}' has 0 rows despite non-empty CSV.")

        # Phase 2: Build PKs, secondary indexes, FKs (NOT VALID + VALIDATE), and ANALYZE
        logger.info(f"Building PKs, indexes, and validating FKs on '{build_schema}'...")
        build_constraints_and_indexes(cursor, build_schema, tables)

        if analytics:
            logger.info(f"Materializing analytical marts inside '{build_schema}'...")
            _materialize_analytics_in_schema(cursor, build_schema)

        # Commit the completed shadow schema before the short swap transaction
        conn.commit()

        # Phase 3: Atomic schema swap inside ONE short transaction
        logger.info(f"Swapping '{build_schema}' -> '{schema}' atomically...")
        swap_schemas_atomically(cursor, schema, build_schema, old_schema)
        record_pipeline_run(cursor, sum(loaded_counts.values()))
        conn.commit()
        logger.info(f"Schema swap committed! Active warehouse schema '{schema}' updated.")

        # Phase 4: Clean up old schema after swap commit
        drop_schema_cascade(cursor, old_schema)
        conn.commit()

        # Post-load verification
        logger.info(f"\n--- Live Warehouse Table Record Verification ({schema}, 10 Tables) ---")
        for table in tables:
            cursor.execute(
                sql.SQL("SELECT COUNT(*) FROM {}.{};").format(
                    sql.Identifier(schema), sql.Identifier(table)
                )
            )
            count = cursor.fetchone()[0]
            logger.info(f"  • {table:<22}: {count:,} rows")

    except Exception as e:
        conn.rollback()
        if cursor is not None:
            try:
                drop_schema_cascade(cursor, build_schema)
                conn.commit()
            except Exception:
                conn.rollback()
        logger.error(
            f"Error during shadow-schema warehouse load: {e}. Rolled back; '{schema}' preserved.",
            exc_info=True,
        )
        raise e
    finally:
        if cursor is not None:
            try:
                cursor.execute("SELECT pg_advisory_unlock(%s);", (ADVISORY_LOCK_ID,))
                conn.commit()
            except Exception:
                pass
            try:
                cursor.close()
            except Exception:
                pass
        conn.close()


def refresh_analytics_marts(target_schema: Optional[str] = None) -> None:
    """Execute sql/analytics/create_analytics_tables.sql to materialize analytical marts."""
    schema = target_schema or os.getenv("DB_SCHEMA") or DB_SCHEMA
    logger.info(f"Materializing analytical marts in schema '{schema}'...")
    conn = get_connection()
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            _materialize_analytics_in_schema(cur, schema)
        conn.commit()
        logger.info("Analytical marts refreshed successfully.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load curated banking CSVs into PostgreSQL via shadow-schema swap.")
    parser.add_argument("--schema", default=None, help="Target serving schema name (default: DB_SCHEMA / 'warehouse').")
    parser.add_argument("--analytics", action="store_true", help="Materialize analytical marts before schema swap.")
    args = parser.parse_args()

    load_all_curated_data(live_schema=args.schema, analytics=args.analytics)
