import getpass
import os
import threading
import time

import psycopg2
import pytest

import scripts.load_postgres as loader

# Configuration for local test database
TEST_DB_NAME = os.getenv("TEST_DB_NAME", "ledgerflow_test_db")
CURRENT_USER = os.getenv("DB_USER", getpass.getuser())
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
TEST_SCHEMA = os.getenv("DB_SCHEMA", "warehouse")


def get_test_db_conn():
    """
    Connects to the explicitly provisioned test database (TEST_DB_NAME) with
    search_path set to the active warehouse schema followed by public.
    Returns None if unreachable, allowing live integration tests to skip cleanly.
    """
    try:
        return psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=TEST_DB_NAME,
            user=CURRENT_USER,
            password=DB_PASSWORD,
            connect_timeout=2,
            options=f"-c search_path={TEST_SCHEMA},public",
        )
    except Exception:
        return None


# Mark tests to skip if PostgreSQL test database is unreachable
conn_check = get_test_db_conn()
POSTGRES_AVAILABLE = conn_check is not None
if conn_check:
    conn_check.close()

pytestmark = pytest.mark.skipif(
    not POSTGRES_AVAILABLE,
    reason=(
        f"PostgreSQL test database '{TEST_DB_NAME}' is not accessible on {DB_HOST}:{DB_PORT}. "
        "CI provisions this via postgres service container; locally, run 'make test-db' or 'docker-compose up -d postgres'."
    ),
)


def _create_sample_curated_datasets(tmp_path, branch_id: int = 10, branch_name: str = "Test Branch"):
    datasets = {
        "branches": (
            "branch_id,branch_name,city,state,opened_date,ifsc_code\n"
            f"{branch_id},{branch_name},Bangalore,KA,2022-01-01,BNK{branch_id:05d}\n"
        ),
        "employees": (
            "employee_id,name,branch_id,role,hire_date,salary\n"
            f"100,Alex River,{branch_id},Teller,2022-02-01,50000.00\n"
        ),
        "customers": (
            "customer_id,name,gender,date_of_birth,city,state,phone,email,occupation,annual_income,join_date,credit_score\n"
            "1000,Sam Smith,Male,1990-01-01,Bangalore,KA,9876543210,sam@example.com,Engineer,90000.00,2022-01-10,750\n"
        ),
        "accounts": (
            "account_id,customer_id,branch_id,account_type,balance,open_date,status\n"
            f"10000,1000,{branch_id},Savings,25000.00,2022-01-15,Active\n"
        ),
        "transactions": (
            "transaction_id,account_id,txn_date,txn_type,amount,channel,merchant_category\n"
            "50000,10000,2026-01-01,Deposit,500.00,Mobile App,Salary\n"
        ),
        "loans": (
            "loan_id,customer_id,branch_id,loan_type,loan_amount,interest_rate,term_months,start_date,status\n"
            f"2000,1000,{branch_id},Personal Loan,10000.00,8.5,24,2024-01-01,Active\n"
        ),
        "loan_payments": (
            "payment_id,loan_id,payment_date,amount_paid,principal_component,interest_component,late_payment_flag\n"
            "8000,2000,2024-02-01,500.00,420.00,80.00,0\n"
        ),
        "cards": (
            "card_id,customer_id,account_id,card_type,issue_date,expiry_date,credit_limit,status\n"
            "3000,1000,10000,Credit - Platinum,2023-01-01,2028-01-01,15000.00,Active\n"
        ),
        "card_transactions": (
            "card_txn_id,card_id,txn_date,merchant_category,amount,is_fraud\n"
            "7000,3000,2026-01-02,Groceries,45.00,0\n"
        ),
        "support_tickets": (
            "ticket_id,customer_id,issue_type,date_opened,date_resolved,status,satisfaction_score\n"
            "9000,1000,Billing,2026-01-05,2026-01-06,Resolved,5\n"
        ),
    }

    test_paths = {}
    for name, content in datasets.items():
        file_path = tmp_path / f"{name}.csv"
        file_path.write_text(content, encoding="utf-8")
        test_paths[name] = str(file_path)
    return test_paths


def _patch_loader_paths(monkeypatch, test_paths):
    monkeypatch.setattr(loader, "BRANCHES_CURATED", test_paths["branches"])
    monkeypatch.setattr(loader, "EMPLOYEES_CURATED", test_paths["employees"])
    monkeypatch.setattr(loader, "CUSTOMERS_CURATED", test_paths["customers"])
    monkeypatch.setattr(loader, "ACCOUNTS_CURATED", test_paths["accounts"])
    monkeypatch.setattr(loader, "TRANSACTIONS_CURATED", test_paths["transactions"])
    monkeypatch.setattr(loader, "LOANS_CURATED", test_paths["loans"])
    monkeypatch.setattr(loader, "LOAN_PAYMENTS_CURATED", test_paths["loan_payments"])
    monkeypatch.setattr(loader, "CARDS_CURATED", test_paths["cards"])
    monkeypatch.setattr(loader, "CARD_TRANSACTIONS_CURATED", test_paths["card_transactions"])
    monkeypatch.setattr(loader, "SUPPORT_TICKETS_CURATED", test_paths["support_tickets"])
    monkeypatch.setattr(loader, "get_connection", get_test_db_conn)
    monkeypatch.setattr(loader, "validate_db_credentials", lambda raise_on_missing=True: True)


def test_real_postgres_advisory_lock_mutual_exclusion():
    """
    Verifies against a live PostgreSQL server that session-level advisory locks
    properly serialize access between two concurrent connections.
    """
    conn1 = get_test_db_conn()
    conn2 = get_test_db_conn()
    assert conn1 is not None and conn2 is not None

    cur1 = conn1.cursor()
    cur2 = conn2.cursor()

    lock_id = 482910471

    try:
        cur1.execute("SELECT pg_try_advisory_lock(%s);", (lock_id,))
        assert cur1.fetchone()[0] is True

        cur2.execute("SELECT pg_try_advisory_lock(%s);", (lock_id,))
        assert cur2.fetchone()[0] is False

        cur1.execute("SELECT pg_advisory_unlock(%s);", (lock_id,))
        assert cur1.fetchone()[0] is True

        cur2.execute("SELECT pg_try_advisory_lock(%s);", (lock_id,))
        assert cur2.fetchone()[0] is True

        cur2.execute("SELECT pg_advisory_unlock(%s);", (lock_id,))
        assert cur2.fetchone()[0] is True
    finally:
        cur1.close()
        cur2.close()
        conn1.close()
        conn2.close()


def test_real_postgres_non_blocking_concurrent_readers(tmp_path, monkeypatch):
    """
    Proves that during a full shadow-schema load (COPY + PK/index/FK build + ALTER SCHEMA RENAME):
    1. A concurrent reader polling the active schema continues to receive the OLD data
       throughout the load build phase.
    2. No reader query is ever blocked for more than 1.0 second.
    3. Immediately after the swap commits, readers see the NEW data.
    """
    # Seed baseline ("old") data via shadow-schema load
    old_dir = tmp_path / "old"
    old_dir.mkdir()
    old_paths = _create_sample_curated_datasets(old_dir, branch_id=101, branch_name="Old Baseline Branch")
    _patch_loader_paths(monkeypatch, old_paths)
    loader.load_all_curated_data(live_schema=TEST_SCHEMA)

    # Prepare refreshed ("new") data
    new_dir = tmp_path / "new"
    new_dir.mkdir()
    new_paths = _create_sample_curated_datasets(new_dir, branch_id=202, branch_name="New Swapped Branch")
    _patch_loader_paths(monkeypatch, new_paths)

    # Inject a deterministic pause during build_constraints_and_indexes so the reader
    # is guaranteed to execute multiple queries while the load is mid-flight.
    real_build = loader.build_constraints_and_indexes
    build_started = threading.Event()

    def slow_build(cursor, schema_name, tables):
        build_started.set()
        time.sleep(0.5)
        real_build(cursor, schema_name, tables)

    monkeypatch.setattr(loader, "build_constraints_and_indexes", slow_build)

    stop_reader = threading.Event()
    observed = []  # list of (branch_name, query_latency_s)
    reader_errors = []

    def reader_loop():
        # Wait until loader is actively building the shadow schema
        build_started.wait(timeout=5.0)
        while not stop_reader.is_set():
            r_conn = None
            try:
                t0 = time.perf_counter()
                r_conn = get_test_db_conn()
                with r_conn.cursor() as r_cur:
                    r_cur.execute("SELECT branch_name FROM branches;")
                    row = r_cur.fetchone()
                latency = time.perf_counter() - t0
                observed.append((row[0] if row else None, latency))
            except Exception as exc:
                reader_errors.append(exc)
            finally:
                if r_conn is not None:
                    r_conn.close()
            time.sleep(0.05)

    reader_thread = threading.Thread(target=reader_loop)
    reader_thread.start()

    try:
        loader.load_all_curated_data(live_schema=TEST_SCHEMA)
        # Allow a couple of post-swap reads
        time.sleep(0.15)
    finally:
        stop_reader.set()
        reader_thread.join(timeout=5.0)

    assert not reader_errors, f"Concurrent reader hit errors during load: {reader_errors}"
    assert len(observed) >= 3, f"Expected multiple concurrent reads during load, got {len(observed)}"

    names_seen = [name for name, _ in observed]
    max_latency = max(lat for _, lat in observed)

    assert "Old Baseline Branch" in names_seen, f"Reader never saw old data during load: {names_seen}"
    assert max_latency < 1.0, f"Concurrent reader was blocked for {max_latency:.3f}s (> 1.0s limit)"

    # Verify post-swap active schema serves the new data
    conn = get_test_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT branch_id, branch_name FROM branches;")
            rows = cur.fetchall()
            assert rows == [(202, "New Swapped Branch")]
    finally:
        conn.close()


def test_real_postgres_full_loader_end_to_end(tmp_path, monkeypatch):
    """
    Executes load_all_curated_data() end-to-end via shadow-schema bulk COPY +
    post-load PK/indexes/FKs + ALTER SCHEMA RENAME swap against live PostgreSQL.
    """
    test_paths = _create_sample_curated_datasets(tmp_path)
    _patch_loader_paths(monkeypatch, test_paths)

    loader.load_all_curated_data(live_schema=TEST_SCHEMA)

    conn = get_test_db_conn()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM branches WHERE branch_id = 10;")
    assert cur.fetchone()[0] == 1
    cur.execute("SELECT COUNT(*) FROM customers WHERE customer_id = 1000;")
    assert cur.fetchone()[0] == 1
    cur.execute("SELECT COUNT(*) FROM accounts WHERE account_id = 10000;")
    assert cur.fetchone()[0] == 1
    cur.execute("SELECT COUNT(*) FROM transactions WHERE transaction_id = 50000;")
    assert cur.fetchone()[0] == 1
    cur.execute("SELECT dataset_size, git_sha FROM pipeline_runs ORDER BY run_id DESC LIMIT 1;")
    run_row = cur.fetchone()
    assert run_row is not None
    assert run_row[0] == 10
    assert bool(run_row[1])

    # Confirm all 11 FKs are validated (convalidated = true) on the swapped schema
    cur.execute(
        """
        SELECT COUNT(*) FROM pg_constraint c
        JOIN pg_namespace n ON n.oid = c.connamespace
        WHERE n.nspname = %s AND c.contype = 'f' AND c.convalidated = TRUE;
        """,
        (TEST_SCHEMA,),
    )
    assert cur.fetchone()[0] == 11

    cur.close()
    conn.close()


def test_real_postgres_full_loader_failure_rollback(tmp_path, monkeypatch):
    """
    Verifies that a FK validation failure during shadow-schema build aborts the load,
    cleans up the build schema, and preserves the active warehouse schema 100% intact.
    """
    base_dir = tmp_path / "base"
    base_dir.mkdir()
    base_paths = _create_sample_curated_datasets(base_dir, branch_id=999, branch_name="Permanent Branch")
    _patch_loader_paths(monkeypatch, base_paths)
    loader.load_all_curated_data(live_schema=TEST_SCHEMA)

    # Now attempt a second load with an orphan customer_id in accounts.csv
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    bad_paths = _create_sample_curated_datasets(bad_dir, branch_id=10, branch_name="Should Not Swap")
    corrupt_accounts = (
        "account_id,customer_id,branch_id,account_type,balance,open_date,status\n"
        "99999,99999999,10,Savings,1000.00,2022-01-01,Active\n"
    )
    acc_path = bad_dir / "accounts.csv"
    acc_path.write_text(corrupt_accounts, encoding="utf-8")
    bad_paths["accounts"] = str(acc_path)
    _patch_loader_paths(monkeypatch, bad_paths)

    with pytest.raises(Exception):
        loader.load_all_curated_data(live_schema=TEST_SCHEMA)

    conn = get_test_db_conn()
    cur = conn.cursor()
    cur.execute("SELECT branch_id, branch_name FROM branches;")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    assert rows == [(999, "Permanent Branch")]
