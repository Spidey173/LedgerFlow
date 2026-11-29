import pandas as pd
from typing import Tuple, Set

from utils.money import (
    LOAN_RECONCILIATION_TOLERANCE,
    ZERO,
    parse_decimal_series,
)
from validation.dlq import split_and_annotate_dlq


def validate_loan_payments(df_raw: pd.DataFrame, valid_loan_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates loan_payments dataframe:
    1. Primary Key: payment_id is not null and unique.
    2. Referential Integrity: loan_id exists in curated loans.
    3. Amount Paid: Decimal and strictly positive (> 0).
    4. Principal & Interest components: non-negative and sum equals amount_paid (within $0.05 Decimal tolerance).
    5. Late payment flag: must be 0 or 1.
    6. Payment Date: valid parseable date.

    Returns: (good_df, bad_df with rejection_reason, validation_stage, pipeline_name, processed_at)
    """
    is_missing_id = df_raw["payment_id"].isna() | (df_raw["payment_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["payment_id"], keep=False)

    loan_id_numeric = pd.to_numeric(df_raw["loan_id"], errors="coerce")
    is_orphan_loan = ~loan_id_numeric.isin(valid_loan_ids)

    amount_dec = parse_decimal_series(df_raw["amount_paid"])
    is_invalid_amount = amount_dec.map(lambda d: d is None or d <= ZERO)

    principal_dec = parse_decimal_series(df_raw["principal_component"])
    interest_dec = parse_decimal_series(df_raw["interest_component"])

    def _invalid_components(p, i, a) -> bool:
        if p is None or i is None or p < ZERO or i < ZERO:
            return True
        if a is not None and abs((p + i) - a) > LOAN_RECONCILIATION_TOLERANCE:
            return True
        return False

    is_invalid_components = pd.Series(
        [_invalid_components(p, i, a) for p, i, a in zip(principal_dec, interest_dec, amount_dec)],
        index=df_raw.index,
        dtype=bool,
    )

    flag_numeric = pd.to_numeric(df_raw["late_payment_flag"], errors="coerce")
    is_invalid_flag = flag_numeric.isna() | (~flag_numeric.isin([0, 1]))

    parsed_dates = pd.to_datetime(df_raw["payment_date"], errors="coerce")
    is_invalid_date = parsed_dates.isna()

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Payment ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Payment ID"),
        (is_orphan_loan, "Referential Integrity", lambda i: f"Loan ID {loan_id_numeric.loc[i]} not found in Curated Loans"),
        (
            is_invalid_amount,
            "Domain Boundary Check",
            lambda i: f"Invalid Amount Paid ({amount_dec.loc[i] if amount_dec.loc[i] is not None else df_raw['amount_paid'].loc[i]})",
        ),
        (is_invalid_components, "Accounting Reconciliation", "Principal and Interest components do not balance to Amount Paid"),
        (is_invalid_flag, "Domain Boundary Check", lambda i: f"Invalid Late Payment Flag ({df_raw['late_payment_flag'].loc[i]})"),
        (is_invalid_date, "Format Validation", lambda i: f"Invalid Payment Date ({df_raw['payment_date'].loc[i]})"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_loan_payments")
