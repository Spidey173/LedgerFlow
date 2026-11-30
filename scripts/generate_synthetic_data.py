"""Deterministic synthetic banking dataset generator with explicit fault injection.

Note: The ~8% injected fault rate and ~92% clean pass rate are by construction
(``_allocate_fault_counts`` targets ``round(total_rows * 0.08)`` faults per table).
"""

import argparse
import csv
import json
import os
import random
import sys
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import (
    PIPELINE_CHUNKSIZES,
    RAW_DIR,
    VALID_ACCOUNT_STATUSES,
    VALID_ACCOUNT_TYPES,
    VALID_CARD_STATUSES,
    VALID_CARD_TYPES,
    VALID_CHANNELS,
    VALID_EMPLOYEE_ROLES,
    VALID_LOAN_STATUSES,
    VALID_LOAN_TYPES,
    VALID_TICKET_STATUSES,
    VALID_TXN_TYPES,
)

CITIES = [
    ("Mumbai", "Maharashtra"),
    ("Pune", "Maharashtra"),
    ("Bengaluru", "Karnataka"),
    ("Hyderabad", "Telangana"),
    ("Chennai", "Tamil Nadu"),
    ("Delhi", "Delhi"),
    ("Ahmedabad", "Gujarat"),
    ("Jaipur", "Rajasthan"),
    ("Kolkata", "West Bengal"),
    ("Bhopal", "Madhya Pradesh"),
]
FIRST_NAMES = ["Aarav", "Anjali", "Diya", "Kabir", "Meera", "Neha", "Pooja", "Rahul", "Rohan", "Vikram"]
LAST_NAMES = ["Desai", "Garcia", "Iyer", "Kapoor", "Mehta", "Nair", "Patel", "Rao", "Sharma", "Verma"]
OCCUPATIONS = ["Salaried - Private", "Salaried - Government", "Self-Employed", "Business Owner", "Retired"]
MERCHANTS = ["Groceries", "Electronics", "Travel", "Fuel", "Utilities", "Education", "Healthcare", "Dining"]
ISSUE_TYPES = ["App Login Issue", "Card Declined", "UPI Timeout", "KYC Update", "Loan Statement", "Fee Dispute"]

ACCOUNT_TYPES = sorted(VALID_ACCOUNT_TYPES)
ACCOUNT_STATUSES = sorted(VALID_ACCOUNT_STATUSES)
TXN_TYPES = sorted(VALID_TXN_TYPES)
CHANNELS = sorted(VALID_CHANNELS)
LOAN_TYPES = sorted(VALID_LOAN_TYPES)
LOAN_STATUSES = sorted(VALID_LOAN_STATUSES)
CARD_TYPES = sorted(VALID_CARD_TYPES)
CARD_STATUSES = sorted(VALID_CARD_STATUSES)
EMPLOYEE_ROLES = sorted(VALID_EMPLOYEE_ROLES)
TICKET_STATUSES = sorted(VALID_TICKET_STATUSES)


def _rand_date(rng: random.Random, start: date, end: date) -> date:
    span = (end - start).days
    return start + timedelta(days=rng.randint(0, max(0, span)))


def _rand_money(rng: random.Random, low_cents: int, high_cents: int) -> Decimal:
    return (Decimal(rng.randint(low_cents, high_cents)) / Decimal("100")).quantize(Decimal("0.01"))


def _compute_table_counts(scale: int) -> Dict[str, int]:
    """Allocate target raw row counts across all 10 tables summing to scale."""
    if scale < 500:
        raise ValueError("--scale must be at least 500 so all 10 tables and fault types fit cleanly.")

    counts = {
        "branches": max(15, int(scale * 0.002)),
        "employees": max(20, int(scale * 0.004)),
        "customers": max(60, int(scale * 0.025)),
        "accounts": max(80, int(scale * 0.035)),
        "loans": max(30, int(scale * 0.012)),
        "cards": max(40, int(scale * 0.018)),
        "support_tickets": max(30, int(scale * 0.012)),
        "loan_payments": max(60, int(scale * 0.10)),
        "transactions": max(100, int(scale * 0.35)),
    }
    used = sum(counts.values())
    counts["card_transactions"] = max(80, scale - used)
    return counts


def _allocate_fault_counts(total_rows: int, fault_specs: List[Tuple[str, str, str]]) -> Dict[str, int]:
    """
    Determine injected fault counts per rule type for a table.
    Every fault type gets at least 1 row (2 rows for duplicate_id and cross_chunk_duplicate_id).
    """
    # Reserve 1 row per non-duplicate fault, 2 for duplicate_id / cross_chunk_duplicate_id
    counts: Dict[str, int] = {}
    for fault_type, _, _ in fault_specs:
        counts[fault_type] = 2 if fault_type in ("duplicate_id", "cross_chunk_duplicate_id") else 1

    min_faults = sum(counts.values())
    target_faults = max(min_faults, int(round(total_rows * 0.08)))
    # Leave at least ~40% clean rows on small tables
    max_faults = max(min_faults, total_rows - max(5, int(total_rows * 0.4)))
    target_faults = min(target_faults, max_faults)

    extra = target_faults - min_faults
    # Keep missing_id at 1 row and duplicate_id / cross_chunk_duplicate_id at 2 rows.
    expandable_types = [
        ft for ft, _, _ in fault_specs if ft not in ("duplicate_id", "cross_chunk_duplicate_id", "missing_id")
    ]
    idx = 0
    while extra > 0 and expandable_types:
        ft = expandable_types[idx % len(expandable_types)]
        counts[ft] += 1
        extra -= 1
        idx += 1
    return counts


def _write_csv(path: str, headers: List[str], rows: List[List[object]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def generate_dataset(
    scale: int = 50000,
    seed: int = 42,
    output_dir: str = RAW_DIR,
    manifest_path: str = None,
    chunk_sizes: Optional[Dict[str, int]] = None,
) -> dict:
    """Generate all 10 banking raw CSVs with valid clean FKs and explicit fault injection."""
    rng = random.Random(seed)
    effective_chunk_sizes = dict(PIPELINE_CHUNKSIZES)
    if chunk_sizes:
        effective_chunk_sizes.update(chunk_sizes)
    table_totals = _compute_table_counts(scale)
    manifest_tables = {}
    flat_faults = []

    def record_faults(table: str, raw_rows: int, clean_rows: int, specs: List[Tuple[str, str, str]], fault_counts: Dict[str, int]):
        injected = sum(fault_counts.values())
        per_type = {}
        for ft, stage, pattern in specs:
            cnt = fault_counts[ft]
            per_type[ft] = {"count": cnt, "validation_stage": stage, "reason_pattern": pattern}
            flat_faults.append(
                {
                    "table": table,
                    "fault_type": ft,
                    "count": cnt,
                    "validation_stage": stage,
                    "reason_pattern": pattern,
                }
            )
        manifest_tables[table] = {
            "raw_rows": raw_rows,
            "clean_rows": clean_rows,
            "injected_faults": injected,
            "faults": per_type,
        }

    # 1. Branches
    br_specs = [
        ("missing_id", "Schema Integrity", "Missing Branch ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Branch ID"),
        ("missing_name", "Domain Boundary Check", "Missing Branch Name"),
        ("missing_city_or_state", "Domain Boundary Check", "Missing City or State"),
        ("invalid_date", "Format Validation", "Invalid Opened Date"),
        ("missing_ifsc", "Domain Boundary Check", "Missing IFSC Code"),
    ]
    br_faults = _allocate_fault_counts(table_totals["branches"], br_specs)
    br_clean = table_totals["branches"] - sum(br_faults.values())
    br_rows = []
    for bid in range(1, br_clean + 1):
        city, state = CITIES[bid % len(CITIES)]
        opened = _rand_date(rng, date(2000, 1, 1), date(2024, 12, 31)).isoformat()
        br_rows.append([bid, f"{city} Branch {bid}", city, state, opened, f"BNK{bid:07d}"])

    next_fid = 10_000_001
    for ft, _, _ in br_specs:
        for _ in range(br_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, f"Fault Branch {fid}", "Mumbai", "Maharashtra", "2020-01-15", f"BNK{fid:07d}"]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_001
            elif ft == "missing_name":
                row[1] = ""
            elif ft == "missing_city_or_state":
                row[2] = ""
            elif ft == "invalid_date":
                row[4] = "not-a-date"
            elif ft == "missing_ifsc":
                row[5] = ""
            br_rows.append(row)

    _write_csv(os.path.join(output_dir, "branches.csv"), ["branch_id", "branch_name", "city", "state", "opened_date", "ifsc_code"], br_rows)
    record_faults("branches", len(br_rows), br_clean, br_specs, br_faults)

    # 2. Employees
    emp_specs = [
        ("missing_id", "Schema Integrity", "Missing Employee ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Employee ID"),
        ("orphan_branch", "Referential Integrity", "not found in Curated Branches"),
        ("invalid_role", "Domain Boundary Check", "Invalid Employee Role"),
        ("non_positive_salary", "Domain Boundary Check", "Invalid Salary"),
        ("invalid_date", "Format Validation", "Invalid Hire Date"),
    ]
    emp_faults = _allocate_fault_counts(table_totals["employees"], emp_specs)
    emp_clean = table_totals["employees"] - sum(emp_faults.values())
    emp_rows = []
    for eid in range(1, emp_clean + 1):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        bid = rng.randint(1, br_clean)
        role = rng.choice(EMPLOYEE_ROLES)
        hire = _rand_date(rng, date(2005, 1, 1), date(2025, 12, 31)).isoformat()
        sal = str(_rand_money(rng, 3000000, 18000000))
        emp_rows.append([eid, name, bid, role, hire, sal])

    for ft, _, _ in emp_specs:
        for _ in range(emp_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, "Fault Employee", 1, "Teller", "2022-05-01", "50000.00"]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_002
            elif ft == "orphan_branch":
                row[2] = 99_999_999
            elif ft == "invalid_role":
                row[3] = "Intern"
            elif ft == "non_positive_salary":
                row[5] = "-100.00"
            elif ft == "invalid_date":
                row[4] = "bad-date"
            emp_rows.append(row)

    _write_csv(os.path.join(output_dir, "employees.csv"), ["employee_id", "name", "branch_id", "role", "hire_date", "salary"], emp_rows)
    record_faults("employees", len(emp_rows), emp_clean, emp_specs, emp_faults)

    # 3. Customers
    cust_specs = [
        ("missing_id", "Schema Integrity", "Missing Customer ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Customer ID"),
        ("invalid_email", "Format Validation", "Invalid Email"),
        ("bad_credit_score", "Domain Boundary Check", "Invalid Credit Score"),
        ("non_positive_income", "Domain Boundary Check", "Non-positive Annual Income"),
    ]
    cust_faults = _allocate_fault_counts(table_totals["customers"], cust_specs)
    cust_clean = table_totals["customers"] - sum(cust_faults.values())
    cust_rows = []
    for cid in range(1, cust_clean + 1):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        gender = rng.choice(["Male", "Female"])
        dob = _rand_date(rng, date(1960, 1, 1), date(2002, 12, 31)).isoformat()
        city, state = CITIES[cid % len(CITIES)]
        phone = f"9{rng.randint(100000000, 999999999)}"
        email = f"customer{cid}@mailbank.com"
        occ = rng.choice(OCCUPATIONS)
        income = str(_rand_money(rng, 25000000, 350000000))
        join_dt = _rand_date(rng, date(2015, 1, 1), date(2025, 12, 31)).isoformat()
        score = rng.randint(300, 850)
        cust_rows.append([cid, name, gender, dob, city, state, phone, email, occ, income, join_dt, score])

    for ft, _, _ in cust_specs:
        for _ in range(cust_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, "Fault Customer", "Male", "1990-01-01", "Mumbai", "Maharashtra", "9123456789", f"fault{fid}@mailbank.com", "Retired", "60000.00", "2022-01-01", 720]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_003
            elif ft == "invalid_email":
                row[7] = "not-an-email"
            elif ft == "bad_credit_score":
                row[11] = 250
            elif ft == "non_positive_income":
                row[9] = "0.00"
            cust_rows.append(row)

    _write_csv(
        os.path.join(output_dir, "customers.csv"),
        ["customer_id", "name", "gender", "date_of_birth", "city", "state", "phone", "email", "occupation", "annual_income", "join_date", "credit_score"],
        cust_rows,
    )
    record_faults("customers", len(cust_rows), cust_clean, cust_specs, cust_faults)

    # 4. Accounts
    acc_specs = [
        ("missing_id", "Schema Integrity", "Missing Account ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Account ID"),
        ("orphan_customer", "Referential Integrity", "not found in Curated Customers"),
        ("negative_balance", "Domain Boundary Check", "Invalid Balance"),
        ("invalid_account_type", "Domain Boundary Check", "Invalid Account Type"),
        ("invalid_status", "Domain Boundary Check", "Invalid Status"),
    ]
    acc_faults = _allocate_fault_counts(table_totals["accounts"], acc_specs)
    acc_clean = table_totals["accounts"] - sum(acc_faults.values())
    acc_rows = []
    acc_to_cust: Dict[int, int] = {}
    for aid in range(1, acc_clean + 1):
        cid = rng.randint(1, cust_clean)
        acc_to_cust[aid] = cid
        bid = rng.randint(1, br_clean)
        atype = rng.choice(ACCOUNT_TYPES)
        bal = str(_rand_money(rng, 10000, 25000000))
        open_dt = _rand_date(rng, date(2016, 1, 1), date(2025, 12, 31)).isoformat()
        status = rng.choice(ACCOUNT_STATUSES)
        acc_rows.append([aid, cid, bid, atype, bal, open_dt, status])

    for ft, _, _ in acc_specs:
        for _ in range(acc_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, 1, "Savings", "1500.00", "2023-01-01", "Active"]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_004
            elif ft == "orphan_customer":
                row[1] = 99_999_999
            elif ft == "negative_balance":
                row[4] = "-50.00"
            elif ft == "invalid_account_type":
                row[3] = "Crypto"
            elif ft == "invalid_status":
                row[6] = "Suspended"
            acc_rows.append(row)

    _write_csv(os.path.join(output_dir, "accounts.csv"), ["account_id", "customer_id", "branch_id", "account_type", "balance", "open_date", "status"], acc_rows)
    record_faults("accounts", len(acc_rows), acc_clean, acc_specs, acc_faults)

    # 5. Transactions
    txn_specs = [
        ("missing_id", "Schema Integrity", "Missing Transaction ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Transaction ID"),
        ("orphan_account", "Referential Integrity", "not found in Curated Accounts"),
        ("non_positive_amount", "Domain Boundary Check", "Invalid Transaction Amount"),
        ("invalid_txn_type", "Domain Boundary Check", "Invalid Transaction Type"),
        ("invalid_channel", "Domain Boundary Check", "Invalid Channel"),
        ("invalid_date", "Format Validation", "Invalid Date format"),
    ]
    if table_totals["transactions"] > effective_chunk_sizes["transactions"]:
        txn_specs.append(("cross_chunk_duplicate_id", "Primary Key Constraint", "seen in earlier chunk"))
    txn_faults = _allocate_fault_counts(table_totals["transactions"], txn_specs)
    txn_clean = table_totals["transactions"] - sum(txn_faults.values())
    txn_rows = []
    for tid in range(1, txn_clean + 1):
        aid = rng.randint(1, acc_clean)
        tdt = _rand_date(rng, date(2018, 1, 1), date(2026, 3, 1)).isoformat()
        ttype = rng.choice(TXN_TYPES)
        amt = str(_rand_money(rng, 100, 5000000))
        chan = rng.choice(CHANNELS)
        merch = rng.choice(MERCHANTS)
        txn_rows.append([tid, aid, tdt, ttype, amt, chan, merch])

    for ft, _, _ in txn_specs:
        for dup_idx in range(txn_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, "2024-06-01", "Deposit", "100.00", "UPI", "Groceries"]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_005
            elif ft == "cross_chunk_duplicate_id":
                # Repeat clean PKs 1, 2 from chunk 1 at the tail (chunk >= 2)
                row[0] = dup_idx + 1
            elif ft == "orphan_account":
                row[1] = 99_999_999
            elif ft == "non_positive_amount":
                row[4] = "0.00"
            elif ft == "invalid_txn_type":
                row[3] = "Wire Hack"
            elif ft == "invalid_channel":
                row[5] = "Fax"
            elif ft == "invalid_date":
                row[2] = "bad-date"
            txn_rows.append(row)

    _write_csv(os.path.join(output_dir, "transactions.csv"), ["transaction_id", "account_id", "txn_date", "txn_type", "amount", "channel", "merchant_category"], txn_rows)
    record_faults("transactions", len(txn_rows), txn_clean, txn_specs, txn_faults)

    # 6. Loans
    loan_specs = [
        ("missing_id", "Schema Integrity", "Missing Loan ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Loan ID"),
        ("orphan_customer", "Referential Integrity", "not found in Curated Customers"),
        ("non_positive_amount", "Domain Boundary Check", "Invalid Loan Amount"),
        ("invalid_interest_rate", "Domain Boundary Check", "Invalid Interest Rate"),
        ("invalid_term_months", "Domain Boundary Check", "Invalid Term Months"),
        ("invalid_loan_type", "Domain Boundary Check", "Invalid Loan Type"),
        ("invalid_status", "Domain Boundary Check", "Invalid Loan Status"),
        ("invalid_date", "Format Validation", "Invalid Start Date"),
    ]
    loan_faults = _allocate_fault_counts(table_totals["loans"], loan_specs)
    loan_clean = table_totals["loans"] - sum(loan_faults.values())
    loan_rows = []
    for lid in range(1, loan_clean + 1):
        cid = rng.randint(1, cust_clean)
        bid = rng.randint(1, br_clean)
        ltype = rng.choice(LOAN_TYPES)
        lamt = str(_rand_money(rng, 1000000, 50000000))
        rate = str(_rand_money(rng, 400, 2400))
        term = rng.choice([12, 24, 36, 48, 60, 120])
        sdt = _rand_date(rng, date(2016, 1, 1), date(2025, 12, 31)).isoformat()
        lstat = rng.choice(LOAN_STATUSES)
        loan_rows.append([lid, cid, bid, ltype, lamt, rate, term, sdt, lstat])

    for ft, _, _ in loan_specs:
        for _ in range(loan_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, 1, "Auto Loan", "25000.00", "8.50", 36, "2023-05-01", "Active"]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_006
            elif ft == "orphan_customer":
                row[1] = 99_999_999
            elif ft == "non_positive_amount":
                row[4] = "0.00"
            elif ft == "invalid_interest_rate":
                row[5] = "65.00"
            elif ft == "invalid_term_months":
                row[6] = 0
            elif ft == "invalid_loan_type":
                row[3] = "Payday Loan"
            elif ft == "invalid_status":
                row[8] = "Pending"
            elif ft == "invalid_date":
                row[7] = "bad-date"
            loan_rows.append(row)

    _write_csv(os.path.join(output_dir, "loans.csv"), ["loan_id", "customer_id", "branch_id", "loan_type", "loan_amount", "interest_rate", "term_months", "start_date", "status"], loan_rows)
    record_faults("loans", len(loan_rows), loan_clean, loan_specs, loan_faults)

    # 7. Loan Payments
    lp_specs = [
        ("missing_id", "Schema Integrity", "Missing Payment ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Payment ID"),
        ("orphan_loan", "Referential Integrity", "not found in Curated Loans"),
        ("non_positive_amount", "Domain Boundary Check", "Invalid Amount Paid"),
        ("reconciliation_mismatch", "Accounting Reconciliation", "do not balance"),
        ("invalid_late_flag", "Domain Boundary Check", "Invalid Late Payment Flag"),
        ("invalid_date", "Format Validation", "Invalid Payment Date"),
    ]
    if table_totals["loan_payments"] > effective_chunk_sizes["loan_payments"]:
        lp_specs.append(("cross_chunk_duplicate_id", "Primary Key Constraint", "seen in earlier chunk"))
    lp_faults = _allocate_fault_counts(table_totals["loan_payments"], lp_specs)
    lp_clean = table_totals["loan_payments"] - sum(lp_faults.values())
    lp_rows = []
    for pid in range(1, lp_clean + 1):
        lid = rng.randint(1, loan_clean)
        pdt = _rand_date(rng, date(2017, 1, 1), date(2026, 3, 1)).isoformat()
        principal = _rand_money(rng, 10000, 1000000)
        interest = _rand_money(rng, 1000, 250000)
        total = (principal + interest).quantize(Decimal("0.01"))
        late = rng.choice([0, 1])
        lp_rows.append([pid, lid, pdt, str(total), str(principal), str(interest), late])

    for ft, _, _ in lp_specs:
        for dup_idx in range(lp_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, "2024-03-01", "500.00", "350.00", "150.00", 0]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_007
            elif ft == "cross_chunk_duplicate_id":
                row[0] = dup_idx + 1
            elif ft == "orphan_loan":
                row[1] = 99_999_999
            elif ft == "non_positive_amount":
                row[3], row[4], row[5] = "0.00", "0.00", "0.00"
            elif ft == "reconciliation_mismatch":
                row[3], row[4], row[5] = "500.00", "300.00", "100.00"
            elif ft == "invalid_late_flag":
                row[6] = 2
            elif ft == "invalid_date":
                row[2] = "bad-date"
            lp_rows.append(row)

    _write_csv(
        os.path.join(output_dir, "loan_payments.csv"),
        ["payment_id", "loan_id", "payment_date", "amount_paid", "principal_component", "interest_component", "late_payment_flag"],
        lp_rows,
    )
    record_faults("loan_payments", len(lp_rows), lp_clean, lp_specs, lp_faults)

    # 8. Cards
    card_specs = [
        ("missing_id", "Schema Integrity", "Missing Card ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Card ID"),
        ("orphan_customer", "Referential Integrity", "not found in Curated Customers"),
        ("orphan_account", "Referential Integrity", "not found in Curated Accounts"),
        ("invalid_card_type", "Domain Boundary Check", "Invalid Card Type"),
        ("invalid_status", "Domain Boundary Check", "Invalid Card Status"),
        ("invalid_date", "Format Validation", "Invalid date format"),
        ("expiry_before_issue", "Chronological Logic", "before issue date"),
        ("negative_credit_limit", "Domain Boundary Check", "Invalid Credit Limit"),
    ]
    card_faults = _allocate_fault_counts(table_totals["cards"], card_specs)
    card_clean = table_totals["cards"] - sum(card_faults.values())
    card_rows = []
    for cdid in range(1, card_clean + 1):
        aid = rng.randint(1, acc_clean)
        cid = acc_to_cust[aid]
        ctype = rng.choice(CARD_TYPES)
        issue = _rand_date(rng, date(2017, 1, 1), date(2024, 12, 31))
        expiry = issue + timedelta(days=365 * 5)
        limit = "0.00" if ctype == "Debit" else str(_rand_money(rng, 1000000, 20000000))
        cstat = rng.choice(CARD_STATUSES)
        card_rows.append([cdid, cid, aid, ctype, issue.isoformat(), expiry.isoformat(), limit, cstat])

    for ft, _, _ in card_specs:
        for _ in range(card_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, 1, "Debit", "2023-01-01", "2028-01-01", "0.00", "Active"]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_008
            elif ft == "orphan_customer":
                row[1] = 99_999_999
            elif ft == "orphan_account":
                row[2] = 99_999_999
            elif ft == "invalid_card_type":
                row[3] = "Gift Card"
            elif ft == "invalid_status":
                row[7] = "Cancelled"
            elif ft == "invalid_date":
                row[4] = "bad-date"
            elif ft == "expiry_before_issue":
                row[4], row[5] = "2025-05-01", "2024-05-01"
            elif ft == "negative_credit_limit":
                row[6] = "-100.00"
            card_rows.append(row)

    _write_csv(
        os.path.join(output_dir, "cards.csv"),
        ["card_id", "customer_id", "account_id", "card_type", "issue_date", "expiry_date", "credit_limit", "status"],
        card_rows,
    )
    record_faults("cards", len(card_rows), card_clean, card_specs, card_faults)

    # 9. Card Transactions
    ct_specs = [
        ("missing_id", "Schema Integrity", "Missing Card Txn ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Card Txn ID"),
        ("orphan_card", "Referential Integrity", "not found in Curated Cards"),
        ("non_positive_amount", "Domain Boundary Check", "Invalid Transaction Amount"),
        ("missing_merchant_category", "Domain Boundary Check", "Missing Merchant Category"),
        ("invalid_date", "Format Validation", "Invalid Txn Date"),
        ("invalid_fraud_flag", "Domain Boundary Check", "Invalid Fraud Flag"),
    ]
    if table_totals["card_transactions"] > effective_chunk_sizes["card_transactions"]:
        ct_specs.append(("cross_chunk_duplicate_id", "Primary Key Constraint", "seen in earlier chunk"))
    ct_faults = _allocate_fault_counts(table_totals["card_transactions"], ct_specs)
    ct_clean = table_totals["card_transactions"] - sum(ct_faults.values())
    ct_rows = []
    for ctid in range(1, ct_clean + 1):
        cdid = rng.randint(1, card_clean)
        tdt = _rand_date(rng, date(2019, 1, 1), date(2026, 3, 1)).isoformat()
        merch = rng.choice(MERCHANTS)
        amt = str(_rand_money(rng, 100, 1500000))
        fraud = 1 if rng.random() < 0.015 else 0
        ct_rows.append([ctid, cdid, tdt, merch, amt, fraud])

    for ft, _, _ in ct_specs:
        for dup_idx in range(ct_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, "2024-06-01", "Groceries", "55.00", 0]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_009
            elif ft == "cross_chunk_duplicate_id":
                row[0] = dup_idx + 1
            elif ft == "orphan_card":
                row[1] = 99_999_999
            elif ft == "non_positive_amount":
                row[4] = "-10.00"
            elif ft == "missing_merchant_category":
                row[3] = ""
            elif ft == "invalid_date":
                row[2] = "bad-date"
            elif ft == "invalid_fraud_flag":
                row[5] = 9
            ct_rows.append(row)

    _write_csv(
        os.path.join(output_dir, "card_transactions.csv"),
        ["card_txn_id", "card_id", "txn_date", "merchant_category", "amount", "is_fraud"],
        ct_rows,
    )
    record_faults("card_transactions", len(ct_rows), ct_clean, ct_specs, ct_faults)

    # 10. Support Tickets
    st_specs = [
        ("missing_id", "Schema Integrity", "Missing Ticket ID"),
        ("duplicate_id", "Primary Key Constraint", "Duplicate Ticket ID"),
        ("orphan_customer", "Referential Integrity", "not found in Curated Customers"),
        ("missing_issue_type", "Domain Boundary Check", "Missing Issue Type"),
        ("invalid_status", "Domain Boundary Check", "Invalid Status"),
        ("invalid_date_opened", "Format Validation", "Invalid Date Opened"),
        ("resolved_before_opened", "Chronological Logic", "before opened"),
        ("invalid_satisfaction_score", "Domain Boundary Check", "Invalid Satisfaction Score"),
    ]
    st_faults = _allocate_fault_counts(table_totals["support_tickets"], st_specs)
    st_clean = table_totals["support_tickets"] - sum(st_faults.values())
    st_rows = []
    for tid in range(1, st_clean + 1):
        cid = rng.randint(1, cust_clean)
        issue = rng.choice(ISSUE_TYPES)
        opened = _rand_date(rng, date(2020, 1, 1), date(2026, 2, 1))
        status = rng.choice(TICKET_STATUSES)
        resolved = "" if status == "Open" else (opened + timedelta(days=rng.randint(0, 14))).isoformat()
        score = rng.randint(1, 5)
        st_rows.append([tid, cid, issue, opened.isoformat(), resolved, status, score])

    for ft, _, _ in st_specs:
        for _ in range(st_faults[ft]):
            fid = next_fid
            next_fid += 1
            row = [fid, 1, "App Login Issue", "2024-06-01", "2024-06-05", "Resolved", 4]
            if ft == "missing_id":
                row[0] = ""
            elif ft == "duplicate_id":
                row[0] = 9_000_010
            elif ft == "orphan_customer":
                row[1] = 99_999_999
            elif ft == "missing_issue_type":
                row[2] = ""
            elif ft == "invalid_status":
                row[5] = "Ignored"
            elif ft == "invalid_date_opened":
                row[3] = "bad-date"
            elif ft == "resolved_before_opened":
                row[3], row[4] = "2024-06-10", "2024-06-01"
            elif ft == "invalid_satisfaction_score":
                row[6] = 6
            st_rows.append(row)

    _write_csv(
        os.path.join(output_dir, "support_tickets.csv"),
        ["ticket_id", "customer_id", "issue_type", "date_opened", "date_resolved", "status", "satisfaction_score"],
        st_rows,
    )
    record_faults("support_tickets", len(st_rows), st_clean, st_specs, st_faults)

    total_raw = sum(t["raw_rows"] for t in manifest_tables.values())
    total_clean = sum(t["clean_rows"] for t in manifest_tables.values())
    total_injected = sum(t["injected_faults"] for t in manifest_tables.values())

    manifest = {
        "scale": scale,
        "seed": seed,
        "chunk_sizes": effective_chunk_sizes,
        "total_raw_rows": total_raw,
        "total_clean_rows": total_clean,
        "total_injected_faults": total_injected,
        "tables": manifest_tables,
        "faults": flat_faults,
    }
    mpath = manifest_path or os.path.join(output_dir, "fault_manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return manifest


def main():
    parser = argparse.ArgumentParser(description="Generate deterministic synthetic banking CSVs with fault injection.")
    parser.add_argument("--scale", type=int, default=50000, help="Target total raw rows across all 10 tables (min 500).")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic PRNG seed.")
    parser.add_argument("--output-dir", default=RAW_DIR, help="Directory to write raw CSVs and fault_manifest.json.")
    parser.add_argument("--manifest", default=None, help="Optional path for fault_manifest.json.")
    args = parser.parse_args()

    manifest = generate_dataset(scale=args.scale, seed=args.seed, output_dir=args.output_dir, manifest_path=args.manifest)
    print(
        f"Generated {manifest['total_raw_rows']:,} raw rows "
        f"({manifest['total_clean_rows']:,} clean, {manifest['total_injected_faults']:,} injected faults) "
        f"with seed={manifest['seed']} -> {args.output_dir}"
    )


if __name__ == "__main__":
    main()
