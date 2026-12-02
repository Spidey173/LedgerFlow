import pandas as pd
from typing import Tuple

from utils.config import EMAIL_REGEX, CREDIT_SCORE_MIN, CREDIT_SCORE_MAX
from utils.money import ZERO, parse_decimal_series
from validation.dlq import split_and_annotate_dlq


def validate_customers(df_raw: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates customers dataframe:
    - customer_id is not null and unique
    - email is valid
    - credit_score between 300 and 850
    - annual_income is Decimal and positive (> 0)

    Returns: (good_df, bad_df with rejection_reason)
    """
    is_missing_id = df_raw["customer_id"].isna() | (df_raw["customer_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["customer_id"], keep=False)
    is_invalid_email = df_raw["email"].isna() | (
        ~df_raw["email"].astype(str).str.strip().str.match(EMAIL_REGEX)
    )
    credit_numeric = pd.to_numeric(df_raw["credit_score"], errors="coerce")
    is_invalid_credit = credit_numeric.isna() | (credit_numeric < CREDIT_SCORE_MIN) | (credit_numeric > CREDIT_SCORE_MAX)
    income_dec = parse_decimal_series(df_raw["annual_income"])
    is_invalid_income = income_dec.map(lambda d: d is None or d <= ZERO)

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Customer ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Customer ID"),
        (is_invalid_email, "Format Validation", "Invalid Email"),
        (is_invalid_credit, "Domain Boundary Check", lambda i: f"Invalid Credit Score ({credit_numeric.loc[i]})"),
        (is_invalid_income, "Domain Boundary Check", "Non-positive Annual Income"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_customers")
