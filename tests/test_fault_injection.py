import pandas as pd

from scripts.generate_synthetic_data import generate_dataset
from scripts.process_accounts import run_accounts_pipeline
from scripts.process_branches import run_branches_pipeline
from scripts.process_card_transactions import run_card_transactions_pipeline
from scripts.process_cards import run_cards_pipeline
from scripts.process_customers import run_customers_pipeline
from scripts.process_employees import run_employees_pipeline
from scripts.process_loan_payments import run_loan_payments_pipeline
from scripts.process_loans import run_loans_pipeline
from scripts.process_support_tickets import run_support_tickets_pipeline
from scripts.process_transactions import run_transactions_pipeline


def test_generator_is_deterministic(tmp_path):
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    m_a = generate_dataset(scale=1000, seed=123, output_dir=str(dir_a))
    m_b = generate_dataset(scale=1000, seed=123, output_dir=str(dir_b))
    assert m_a == m_b
    for csv_file in dir_a.glob("*.csv"):
        assert csv_file.read_bytes() == (dir_b / csv_file.name).read_bytes()


def test_fault_injection_zero_false_positives_and_exact_per_fault_catch(tmp_path):
    """Generate 5k rows with injected faults (including cross-chunk PK duplicates) and verify exact recall."""
    raw_dir = tmp_path / "raw"
    cur_dir = tmp_path / "curated"
    bad_dir = tmp_path / "bad_records"

    test_chunk_sizes = {
        "transactions": 500,
        "loan_payments": 200,
        "card_transactions": 500,
    }
    manifest = generate_dataset(scale=5000, seed=42, output_dir=str(raw_dir), chunk_sizes=test_chunk_sizes)
    assert manifest["total_raw_rows"] == 5000

    for chunked_table in ("transactions", "loan_payments", "card_transactions"):
        assert "cross_chunk_duplicate_id" in manifest["tables"][chunked_table]["faults"]
        assert manifest["tables"][chunked_table]["faults"]["cross_chunk_duplicate_id"]["count"] == 2

    run_branches_pipeline(
        raw_path=str(raw_dir / "branches.csv"),
        curated_path=str(cur_dir / "branches.csv"),
        bad_path=str(bad_dir / "branches_bad.csv"),
    )
    run_employees_pipeline(
        raw_path=str(raw_dir / "employees.csv"),
        branches_curated_path=str(cur_dir / "branches.csv"),
        curated_path=str(cur_dir / "employees.csv"),
        bad_path=str(bad_dir / "employees_bad.csv"),
    )
    run_customers_pipeline(
        raw_path=str(raw_dir / "customers.csv"),
        curated_path=str(cur_dir / "customers.csv"),
        bad_path=str(bad_dir / "customers_bad.csv"),
    )
    run_accounts_pipeline(
        raw_path=str(raw_dir / "accounts.csv"),
        customers_curated_path=str(cur_dir / "customers.csv"),
        branches_curated_path=str(cur_dir / "branches.csv"),
        curated_path=str(cur_dir / "accounts.csv"),
        bad_path=str(bad_dir / "accounts_bad.csv"),
    )
    run_transactions_pipeline(
        raw_path=str(raw_dir / "transactions.csv"),
        accounts_curated_path=str(cur_dir / "accounts.csv"),
        curated_path=str(cur_dir / "transactions.csv"),
        bad_path=str(bad_dir / "transactions_bad.csv"),
        chunksize=test_chunk_sizes["transactions"],
    )
    run_loans_pipeline(
        raw_path=str(raw_dir / "loans.csv"),
        customers_curated_path=str(cur_dir / "customers.csv"),
        branches_curated_path=str(cur_dir / "branches.csv"),
        curated_path=str(cur_dir / "loans.csv"),
        bad_path=str(bad_dir / "loans_bad.csv"),
    )
    run_loan_payments_pipeline(
        raw_path=str(raw_dir / "loan_payments.csv"),
        loans_curated_path=str(cur_dir / "loans.csv"),
        curated_path=str(cur_dir / "loan_payments.csv"),
        bad_path=str(bad_dir / "loan_payments_bad.csv"),
        chunksize=test_chunk_sizes["loan_payments"],
    )
    run_cards_pipeline(
        raw_path=str(raw_dir / "cards.csv"),
        customers_curated_path=str(cur_dir / "customers.csv"),
        accounts_curated_path=str(cur_dir / "accounts.csv"),
        curated_path=str(cur_dir / "cards.csv"),
        bad_path=str(bad_dir / "cards_bad.csv"),
    )
    run_card_transactions_pipeline(
        raw_path=str(raw_dir / "card_transactions.csv"),
        cards_curated_path=str(cur_dir / "cards.csv"),
        curated_path=str(cur_dir / "card_transactions.csv"),
        bad_path=str(bad_dir / "card_transactions_bad.csv"),
        chunksize=test_chunk_sizes["card_transactions"],
    )
    run_support_tickets_pipeline(
        raw_path=str(raw_dir / "support_tickets.csv"),
        customers_curated_path=str(cur_dir / "customers.csv"),
        curated_path=str(cur_dir / "support_tickets.csv"),
        bad_path=str(bad_dir / "support_tickets_bad.csv"),
    )

    pk_by_table = {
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

    for table, t_info in manifest["tables"].items():
        cur_df = pd.read_csv(cur_dir / f"{table}.csv")
        bad_df = pd.read_csv(bad_dir / f"{table}_bad.csv")
        pk = pk_by_table[table]

        # Exact row counts & zero false positives (clean IDs are 1..clean_rows)
        assert len(cur_df) == t_info["clean_rows"], f"{table} clean mismatch"
        assert len(bad_df) == t_info["injected_faults"], f"{table} quarantined mismatch"
        assert set(cur_df[pk].astype(int)) == set(range(1, t_info["clean_rows"] + 1))

        # Per fault-type exact catch count (including cross_chunk_duplicate_id)
        for fault_type, f_info in t_info["faults"].items():
            matched = bad_df["rejection_reason"].astype(str).str.contains(
                f_info["reason_pattern"], regex=False
            ).sum()
            assert matched == f_info["count"], (
                f"{table}.{fault_type}: injected={f_info['count']} != caught={matched}"
            )

