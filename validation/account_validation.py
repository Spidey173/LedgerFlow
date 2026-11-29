import pandas as pd
from typing import Tuple, Set

from utils.config import VALID_ACCOUNT_TYPES, VALID_ACCOUNT_STATUSES
from validation.dlq import split_and_annotate_dlq


def validate_accounts(df_raw: pd.DataFrame, valid_customer_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates accounts dataframe:
    - account_id is not null and unique
    - customer_id exists in curated customers dataset (Referential Integrity)
    - balance is valid numeric and >= 0
    - account_type in approved bank account types
    - status in approved account statuses

    Returns: (good_df, bad_df with rejection_reason)
    """
    is_missing_id = df_raw["account_id"].isna() | (df_raw["account_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["account_id"], keep=False)

    cust_id_numeric = pd.to_numeric(df_raw["customer_id"], errors="coerce")
    is_orphan_customer = ~cust_id_numeric.isin(valid_customer_ids)

    balance_numeric = pd.to_numeric(df_raw["balance"], errors="coerce")
    is_invalid_balance = balance_numeric.isna() | (balance_numeric < 0)

    valid_types_upper = {t.upper() for t in VALID_ACCOUNT_TYPES}
    account_type_clean = df_raw["account_type"].astype(str).str.strip()
    is_invalid_type = ~account_type_clean.str.upper().isin(valid_types_upper)

    status_clean = df_raw["status"].astype(str).str.strip().str.capitalize()
    is_invalid_status = ~status_clean.isin(VALID_ACCOUNT_STATUSES)

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Account ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Account ID"),
        (is_orphan_customer, "Referential Integrity", lambda i: f"Customer ID {cust_id_numeric.loc[i]} not found in Curated Customers"),
        (is_invalid_balance, "Domain Boundary Check", lambda i: f"Invalid Balance ({balance_numeric.loc[i]})"),
        (is_invalid_type, "Domain Boundary Check", lambda i: f"Invalid Account Type ({account_type_clean.loc[i]})"),
        (is_invalid_status, "Domain Boundary Check", lambda i: f"Invalid Status ({status_clean.loc[i]})"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_accounts")
