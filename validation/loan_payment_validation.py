import pandas as pd
from typing import Tuple, Set
from utils.money import (
    LOAN_RECONCILIATION_TOLERANCE,
    ZERO,
    parse_decimal_series,
)

def validate_loan_payments(df_raw: pd.DataFrame, valid_loan_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates loan_payments dataframe:
    1. Primary Key: payment_id is not null and unique.
    2. Referential Integrity: loan_id exists in curated loans.
    3. Amount Paid: numeric and strictly positive (> 0).
    4. Principal & Interest components: non-negative and sum equals amount_paid (within tolerance).
    5. Late payment flag: must be 0 or 1.
    6. Payment Date: valid parseable date.

    Returns: (good_df, bad_df with rejection_reason, validation_stage, pipeline_name, processed_at)
    """
    # 1. Primary Key
    is_missing_id = df_raw["payment_id"].isna() | (df_raw["payment_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["payment_id"], keep=False)

    # 2. Referential integrity: loan_id in valid_loan_ids
    loan_id_numeric = pd.to_numeric(df_raw["loan_id"], errors="coerce")
    is_orphan_loan = ~loan_id_numeric.isin(valid_loan_ids)

    # 3. Amount Paid > 0 (parsed as Decimal from string without float64)
    amount_dec = parse_decimal_series(df_raw["amount_paid"])
    is_invalid_amount = amount_dec.map(lambda d: d is None or d <= ZERO)

    # 4. Principal & Interest components consistency (exact Decimal reconciliation)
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

    # 5. Late payment flag (0 or 1)
    flag_numeric = pd.to_numeric(df_raw["late_payment_flag"], errors="coerce")
    is_invalid_flag = flag_numeric.isna() | (~flag_numeric.isin([0, 1]))

    # 6. Payment date valid
    parsed_dates = pd.to_datetime(df_raw["payment_date"], errors="coerce")
    is_invalid_date = parsed_dates.isna()

    # Consolidate
    is_bad = (
        is_missing_id
        | is_duplicate_id
        | is_orphan_loan
        | is_invalid_amount
        | is_invalid_components
        | is_invalid_flag
        | is_invalid_date
    )

    bad_df = df_raw[is_bad].copy()
    good_df = df_raw[~is_bad].copy()

    if not bad_df.empty:
        now_str = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
        bad_indices = bad_df.index
        reasons_list = []
        stages_list = []

        for i in bad_indices:
            reasons = []
            stages = []
            if is_missing_id.loc[i]:
                reasons.append("Missing Payment ID")
                stages.append("Schema Integrity")
            if is_duplicate_id.loc[i]:
                reasons.append("Duplicate Payment ID")
                stages.append("Primary Key Constraint")
            if is_orphan_loan.loc[i]:
                reasons.append(f"Loan ID {loan_id_numeric.loc[i]} not found in Curated Loans")
                stages.append("Referential Integrity")
            if is_invalid_amount.loc[i]:
                amt_display = amount_dec.loc[i] if amount_dec.loc[i] is not None else df_raw["amount_paid"].loc[i]
                reasons.append(f"Invalid Amount Paid ({amt_display})")
                stages.append("Domain Boundary Check")
            if is_invalid_components.loc[i]:
                reasons.append("Principal and Interest components do not balance to Amount Paid")
                stages.append("Accounting Reconciliation")
            if is_invalid_flag.loc[i]:
                reasons.append(f"Invalid Late Payment Flag ({df_raw['late_payment_flag'].loc[i]})")
                stages.append("Domain Boundary Check")
            if is_invalid_date.loc[i]:
                reasons.append(f"Invalid Payment Date ({df_raw['payment_date'].loc[i]})")
                stages.append("Format Validation")

            reasons_list.append("; ".join(reasons))
            stages_list.append("; ".join(dict.fromkeys(stages)))

        bad_df["rejection_reason"] = reasons_list
        bad_df["validation_stage"] = stages_list
        bad_df["pipeline_name"] = "process_loan_payments"
        bad_df["processed_at"] = now_str

    return good_df, bad_df
