import pandas as pd
from typing import Tuple

from validation.dlq import split_and_annotate_dlq


def validate_branches(df_raw: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates branches dataset:
    - branch_id is not null and unique
    - branch_name, city, state are not empty
    - opened_date is a valid date
    - ifsc_code is non-empty string
    """
    is_missing_id = df_raw["branch_id"].isna() | (df_raw["branch_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["branch_id"], keep=False)
    is_missing_name = df_raw["branch_name"].isna() | (df_raw["branch_name"].astype(str).str.strip() == "")
    is_missing_city_or_state = (
        df_raw["city"].isna()
        | (df_raw["city"].astype(str).str.strip() == "")
        | df_raw["state"].isna()
        | (df_raw["state"].astype(str).str.strip() == "")
    )
    is_invalid_date = pd.to_datetime(df_raw["opened_date"], errors="coerce").isna()
    is_missing_ifsc = df_raw["ifsc_code"].isna() | (df_raw["ifsc_code"].astype(str).str.strip() == "")

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Branch ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Branch ID"),
        (is_missing_name, "Domain Boundary Check", "Missing Branch Name"),
        (is_missing_city_or_state, "Domain Boundary Check", "Missing City or State"),
        (is_invalid_date, "Format Validation", "Invalid Opened Date"),
        (is_missing_ifsc, "Domain Boundary Check", "Missing IFSC Code"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_branches")
