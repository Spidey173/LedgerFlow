from decimal import Decimal
import io

import numpy as np
import pandas as pd
import pytest

from cloud_aws.flink_transaction_processor import process_transaction_event
from scripts.process_loan_payments import run_loan_payments_pipeline
from transformation.account_transform import transform_accounts
from transformation.card_transaction_transform import transform_card_transactions
from transformation.card_transform import transform_cards
from transformation.customer_transform import transform_customers
from transformation.employee_transform import transform_employees
from transformation.loan_payment_transform import transform_loan_payments
from transformation.loan_transform import transform_loans
from transformation.transaction_transform import transform_transactions
from utils.money import parse_decimal_series
from validation.account_validation import validate_accounts
from validation.loan_payment_validation import validate_loan_payments
from validation.loan_validation import validate_loans
from validation.transaction_validation import validate_transactions


def test_loan_reconciliation_float_binary_drift_cases_pass_with_decimal():
    """Cases where binary float64 arithmetic exceeds 0.05 tolerance but exact Decimal is <= 0.05."""
    # Sanity check: these exact inputs fail under float64 math
    assert abs((0.10 + 0.20) - 0.25) > 0.05
    assert abs((1.10 + 2.20) - 3.25) > 0.05
    assert abs((100.10 + 200.20) - 300.35) > 0.05

    df = pd.DataFrame([
        {
            "payment_id": 1,
            "loan_id": 10,
            "amount_paid": "0.25",
            "principal_component": "0.10",
            "interest_component": "0.20",
            "late_payment_flag": 0,
            "payment_date": "2026-01-15",
        },
        {
            "payment_id": 2,
            "loan_id": 10,
            "amount_paid": "3.25",
            "principal_component": "1.10",
            "interest_component": "2.20",
            "late_payment_flag": 0,
            "payment_date": "2026-01-15",
        },
        {
            "payment_id": 3,
            "loan_id": 10,
            "amount_paid": "300.35",
            "principal_component": "100.10",
            "interest_component": "200.20",
            "late_payment_flag": 0,
            "payment_date": "2026-01-15",
        },
    ])

    good, bad = validate_loan_payments(df, valid_loan_ids={10})
    assert len(good) == 3
    assert len(bad) == 0


def test_loan_reconciliation_exact_tolerance_boundary_rejections():
    """Verify values strictly beyond the $0.05 Decimal tolerance are rejected."""
    df = pd.DataFrame([
        {
            "payment_id": 4,
            "loan_id": 10,
            "amount_paid": "0.24",
            "principal_component": "0.10",
            "interest_component": "0.20",
            "late_payment_flag": 0,
            "payment_date": "2026-01-15",
        },
        {
            "payment_id": 5,
            "loan_id": 10,
            "amount_paid": "300.36",
            "principal_component": "100.10",
            "interest_component": "200.20",
            "late_payment_flag": 0,
            "payment_date": "2026-01-15",
        },
    ])

    good, bad = validate_loan_payments(df, valid_loan_ids={10})
    assert len(good) == 0
    assert len(bad) == 2
    assert all("do not balance" in reason for reason in bad["rejection_reason"])


def test_money_transforms_quantize_half_up_without_float_rounding_bugs():
    """Inputs like 2.675 and 1.015 round down under float64, but quantize cleanly with Decimal."""
    assert round(2.675, 2) == 2.67
    assert round(1.015, 2) == 1.01

    acc = transform_accounts(pd.DataFrame([{
        "account_id": 1, "customer_id": 2, "branch_id": 3,
        "account_type": "savings", "balance": "2.675",
        "open_date": "2026-01-01", "status": "active",
    }]))
    assert acc.loc[0, "balance"] == Decimal("2.68")
    assert isinstance(acc.loc[0, "balance"], Decimal)

    txn = transform_transactions(pd.DataFrame([{
        "transaction_id": 1, "account_id": 1, "txn_date": "2026-01-01",
        "txn_type": "deposit", "amount": "1.015",
        "channel": "upi", "merchant_category": "retail",
    }]))
    assert txn.loc[0, "amount"] == Decimal("1.02")
    assert isinstance(txn.loc[0, "amount"], Decimal)

    card_txn = transform_card_transactions(pd.DataFrame([{
        "card_txn_id": 1, "card_id": 1, "txn_date": "2026-01-01",
        "merchant_category": "groceries", "amount": "2.675", "is_fraud": 0,
    }]))
    assert card_txn.loc[0, "amount"] == Decimal("2.68")

    card = transform_cards(pd.DataFrame([{
        "card_id": 1, "customer_id": 2, "account_id": 1,
        "card_type": "credit", "issue_date": "2026-01-01",
        "expiry_date": "2029-01-01", "credit_limit": "5000.005", "status": "active",
    }]))
    assert card.loc[0, "credit_limit"] == Decimal("5000.01")

    emp = transform_employees(pd.DataFrame([{
        "employee_id": 1, "name": "alice", "branch_id": 1,
        "role": "analyst", "hire_date": "2025-01-01", "salary": "75000.005",
    }]))
    assert emp.loc[0, "salary"] == Decimal("75000.01")

    cust = transform_customers(pd.DataFrame([{
        "customer_id": 1, "name": "bob", "email": "BOB@EXAMPLE.COM",
        "annual_income": "1234567890123.45", "credit_score": 750,
    }]))
    assert cust.loc[0, "annual_income"] == Decimal("1234567890123.45")

    loan = transform_loans(pd.DataFrame([{
        "loan_id": 1, "customer_id": 1, "branch_id": 1,
        "loan_type": "home", "loan_amount": "250000.005",
        "interest_rate": "7.125", "term_months": 120,
        "start_date": "2026-01-01", "status": "active",
    }]))
    assert loan.loc[0, "loan_amount"] == Decimal("250000.01")
    assert loan.loc[0, "interest_rate"] == Decimal("7.13")

    lp = transform_loan_payments(pd.DataFrame([{
        "payment_id": 1, "loan_id": 1, "payment_date": "2026-02-01",
        "amount_paid": "100.30", "principal_component": "80.10",
        "interest_component": "20.20", "late_payment_flag": 0,
    }]))
    assert lp.loc[0, "amount_paid"] == Decimal("100.30")
    assert lp.loc[0, "principal_component"] == Decimal("80.10")
    assert lp.loc[0, "interest_component"] == Decimal("20.20")

    # Verify CSV serialization for PostgreSQL COPY into NUMERIC(15, 2)
    csv_buf = io.StringIO()
    lp.to_csv(csv_buf, index=False)
    assert "100.30,80.10,20.20" in csv_buf.getvalue()


def test_flink_processor_uses_decimal_amounts():
    """Streaming processor parses amounts as quantized Decimal without float drift."""
    normal = process_transaction_event({"transaction_id": 1, "amount": "2.675", "channel": "UPI"})
    assert isinstance(normal["amount"], Decimal)
    assert normal["amount"] == Decimal("2.68")
    assert normal["is_flagged"] is False

    flagged = process_transaction_event({"transaction_id": 2, "amount": "9999.995", "channel": "Online"})
    assert flagged["amount"] == Decimal("10000.00")
    assert flagged["is_flagged"] is True
    assert flagged["risk_reason"] == "HIGH_VALUE_TRANSACTION_ALERT"


def test_loan_payments_csv_pipeline_preserves_decimal_strings(tmp_path):
    """End-to-end CSV read -> validate -> transform -> CSV write never loses float precision."""
    loans_curated = tmp_path / "loans.csv"
    loans_curated.write_text("loan_id\n10\n", encoding="utf-8")

    raw_csv = tmp_path / "loan_payments_raw.csv"
    raw_csv.write_text(
        "payment_id,loan_id,payment_date,amount_paid,principal_component,interest_component,late_payment_flag\n"
        "1,10,2026-01-15,0.25,0.10,0.20,0\n"
        "2,10,2026-01-15,0.24,0.10,0.20,0\n",
        encoding="utf-8",
    )

    curated_csv = tmp_path / "loan_payments_curated.csv"
    bad_csv = tmp_path / "loan_payments_bad.csv"

    summary = run_loan_payments_pipeline(
        raw_path=str(raw_csv),
        loans_curated_path=str(loans_curated),
        curated_path=str(curated_csv),
        bad_path=str(bad_csv),
    )

    assert summary["total_records"] == 2
    assert summary["curated_records"] == 1
    assert summary["bad_records"] == 1
    assert "0.25,0.10,0.20" in curated_csv.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("100", True),
        ("123.45", True),
        ("12.3456", True),
        ("999999999999.99", True),
        ("9007199254740993.01", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("0.00", False),
        ("-10.00", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_transactions_amount_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for transaction amounts."""
    df = pd.DataFrame([{
        "transaction_id": 1,
        "account_id": 10,
        "amount": raw_value,
        "txn_type": "Deposit",
        "channel": "UPI",
        "txn_date": "2026-01-01",
    }])
    good, bad = validate_transactions(df, valid_account_ids={10})
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Invalid Transaction Amount" in bad.iloc[0]["rejection_reason"]
        assert bad.iloc[0]["validation_stage"] == "Domain Boundary Check"


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("0.00", True),
        ("100", True),
        ("123.45", True),
        ("2.675", True),
        ("999999999999.99", True),
        ("9007199254740993.99", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("-0.01", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_accounts_balance_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for account balances."""
    df = pd.DataFrame([{
        "account_id": 1,
        "customer_id": 1,
        "branch_id": 1,
        "account_type": "Savings",
        "balance": raw_value,
        "status": "Active",
    }])
    good, bad = validate_accounts(df, valid_customer_ids={1}, valid_branch_ids={1})
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Invalid Balance" in bad.iloc[0]["rejection_reason"]
        assert bad.iloc[0]["validation_stage"] == "Domain Boundary Check"


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("100", True),
        ("123.45", True),
        ("250000.005", True),
        ("999999999999.99", True),
        ("9007199254740993.50", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("0.00", False),
        ("-500.00", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_loans_amount_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for loan amounts."""
    df = pd.DataFrame([{
        "loan_id": 1,
        "customer_id": 1,
        "branch_id": 1,
        "loan_amount": raw_value,
        "interest_rate": "5.0",
        "term_months": 12,
        "loan_type": "Personal Loan",
        "status": "Active",
        "start_date": "2026-01-01",
    }])
    good, bad = validate_loans(df, valid_customer_ids={1}, valid_branch_ids={1})
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Invalid Loan Amount" in bad.iloc[0]["rejection_reason"]
        assert bad.iloc[0]["validation_stage"] == "Domain Boundary Check"


def test_decimal_precision_010_plus_020_equals_030_without_float_drift():
    """Verify precision-sensitive 0.10 + 0.20 == 0.30 using parse_decimal_series without float drift."""
    assert (0.10 + 0.20) != 0.30  # float64 drift baseline
    parsed = parse_decimal_series(pd.Series(["0.10", "0.20", "0.30"]))
    assert parsed.iloc[0] + parsed.iloc[1] == parsed.iloc[2]
    assert parsed.iloc[2] == Decimal("0.30")
    assert all(isinstance(v, Decimal) for v in parsed)


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("0.00", True),
        ("5000", True),
        ("123.45", True),
        ("5000.005", True),
        ("999999999999.99", True),
        ("9007199254740993.01", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("-0.01", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_cards_credit_limit_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for card credit limits."""
    from validation.card_validation import validate_cards

    df = pd.DataFrame([{
        "card_id": 1,
        "customer_id": 10,
        "account_id": 100,
        "card_type": "Credit - Gold",
        "status": "Active",
        "issue_date": "2024-01-01",
        "expiry_date": "2028-01-01",
        "credit_limit": raw_value,
    }])
    good, bad = validate_cards(df, valid_customer_ids={10}, valid_account_ids={100})
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Invalid Credit Limit" in bad.iloc[0]["rejection_reason"]


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("100", True),
        ("42.50", True),
        ("2.675", True),
        ("999999999999.99", True),
        ("9007199254740993.01", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("0.00", False),
        ("-5.00", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_card_transactions_amount_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for card transaction amounts."""
    from validation.card_transaction_validation import validate_card_transactions

    df = pd.DataFrame([{
        "card_txn_id": 1,
        "card_id": 10,
        "amount": raw_value,
        "merchant_category": "Groceries",
        "txn_date": "2026-01-01",
        "is_fraud": 0,
    }])
    good, bad = validate_card_transactions(df, valid_card_ids={10})
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Invalid Transaction Amount" in bad.iloc[0]["rejection_reason"]


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("50000", True),
        ("75000.50", True),
        ("75000.005", True),
        ("999999999999.99", True),
        ("9007199254740993.01", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("0.00", False),
        ("-100.00", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_employees_salary_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for employee salaries."""
    from validation.employee_validation import validate_employees

    df = pd.DataFrame([{
        "employee_id": 1,
        "branch_id": 10,
        "role": "Teller",
        "salary": raw_value,
        "hire_date": "2024-01-01",
    }])
    good, bad = validate_employees(df, valid_branch_ids={10})
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Invalid Salary" in bad.iloc[0]["rejection_reason"]


@pytest.mark.parametrize(
    "raw_value,expected_valid",
    [
        ("85000", True),
        ("85000.25", True),
        ("85000.125", True),
        ("999999999999.99", True),
        ("9007199254740993.01", True),
        ("0.10", True),
        ("0.20", True),
        ("0.30", True),
        ("0.00", False),
        ("-1000.00", False),
        ("abc", False),
        ("12.3.4", False),
        ("1,000", False),
        ("", False),
        (None, False),
        (np.nan, False),
    ],
)
def test_validate_customers_annual_income_decimal_parametrized(raw_value, expected_valid):
    """Parametrized Decimal validation for customer annual income."""
    from validation.customer_validation import validate_customers

    df = pd.DataFrame([{
        "customer_id": 1,
        "email": "user@example.com",
        "credit_score": 720,
        "annual_income": raw_value,
    }])
    good, bad = validate_customers(df)
    if expected_valid:
        assert len(good) == 1
        assert len(bad) == 0
    else:
        assert len(good) == 0
        assert len(bad) == 1
        assert "Non-positive Annual Income" in bad.iloc[0]["rejection_reason"]



