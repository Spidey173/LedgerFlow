import pandas as pd
from typing import Tuple, Set

from utils.config import VALID_CARD_TYPES, VALID_CARD_STATUSES
from utils.money import ZERO, parse_decimal_series
from validation.dlq import split_and_annotate_dlq


def validate_cards(
    df_raw: pd.DataFrame,
    valid_customer_ids: Set[int],
    valid_account_ids: Set[int],
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates cards dataframe:
    1. Primary Key: card_id is not null and unique.
    2. Referential Integrity: customer_id and account_id exist in curated parents.
    3. Card Type: belongs to approved bank card types.
    4. Status: belongs to approved card statuses (Active, Blocked, Expired).
    5. Dates: issue_date and expiry_date are parseable dates; expiry_date >= issue_date.
    6. Credit Limit: Decimal and >= 0.

    Returns: (good_df, bad_df with rejection_reason, validation_stage, pipeline_name, processed_at)
    """
    is_missing_id = df_raw["card_id"].isna() | (df_raw["card_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["card_id"], keep=False)

    cust_id_numeric = pd.to_numeric(df_raw["customer_id"], errors="coerce")
    is_orphan_customer = ~cust_id_numeric.isin(valid_customer_ids)

    acc_id_numeric = pd.to_numeric(df_raw["account_id"], errors="coerce")
    is_orphan_account = ~acc_id_numeric.isin(valid_account_ids)

    valid_types_upper = {t.upper() for t in VALID_CARD_TYPES}
    card_type_str = df_raw["card_type"].astype(str).str.strip()
    is_invalid_type = ~card_type_str.str.upper().isin(valid_types_upper)

    valid_status_upper = {s.upper() for s in VALID_CARD_STATUSES}
    status_str = df_raw["status"].astype(str).str.strip()
    is_invalid_status = ~status_str.str.upper().isin(valid_status_upper)

    issue_date_parsed = pd.to_datetime(df_raw["issue_date"], errors="coerce")
    expiry_date_parsed = pd.to_datetime(df_raw["expiry_date"], errors="coerce")
    is_invalid_dates = issue_date_parsed.isna() | expiry_date_parsed.isna()
    is_expiry_before_issue = (~is_invalid_dates) & (expiry_date_parsed < issue_date_parsed)

    limit_dec = parse_decimal_series(df_raw["credit_limit"])
    is_invalid_limit = limit_dec.map(lambda d: d is None or d < ZERO)

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Card ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Card ID"),
        (is_orphan_customer, "Referential Integrity", lambda i: f"Customer ID {cust_id_numeric.loc[i]} not found in Curated Customers"),
        (is_orphan_account, "Referential Integrity", lambda i: f"Account ID {acc_id_numeric.loc[i]} not found in Curated Accounts"),
        (is_invalid_type, "Domain Boundary Check", lambda i: f"Invalid Card Type ({card_type_str.loc[i]})"),
        (is_invalid_status, "Domain Boundary Check", lambda i: f"Invalid Card Status ({status_str.loc[i]})"),
        (is_invalid_dates, "Format Validation", "Invalid date format in issue_date or expiry_date"),
        (is_expiry_before_issue, "Chronological Logic", lambda i: f"Expiry date ({expiry_date_parsed.loc[i]}) before issue date ({issue_date_parsed.loc[i]})"),
        (
            is_invalid_limit,
            "Domain Boundary Check",
            lambda i: f"Invalid Credit Limit ({limit_dec.loc[i] if limit_dec.loc[i] is not None else df_raw['credit_limit'].loc[i]})",
        ),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_cards")
