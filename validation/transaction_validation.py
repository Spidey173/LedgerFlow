import pandas as pd
from typing import Tuple, Set

from utils.config import VALID_TXN_TYPES, VALID_CHANNELS
from utils.money import ZERO, parse_decimal_series
from validation.dlq import split_and_annotate_dlq


def validate_transactions(df_raw: pd.DataFrame, valid_account_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates transactions dataframe:
    1. Primary Key: transaction_id is not null and unique.
    2. Referential Integrity: account_id exists in curated accounts.
    3. Amount: Decimal and strictly positive (> 0).
    4. Transaction Type: belongs to approved bank txn types.
    5. Channel: belongs to approved transaction channels.
    6. Date: valid parseable date.

    Returns: (good_df, bad_df with rejection_reason, validation_stage, pipeline_name, processed_at)
    """
    is_missing_id = df_raw["transaction_id"].isna() | (df_raw["transaction_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["transaction_id"], keep=False)

    acc_id_numeric = pd.to_numeric(df_raw["account_id"], errors="coerce")
    is_orphan_account = ~acc_id_numeric.isin(valid_account_ids)

    amount_dec = parse_decimal_series(df_raw["amount"])
    is_invalid_amount = amount_dec.map(lambda d: d is None or d <= ZERO)

    valid_types_upper = {t.upper() for t in VALID_TXN_TYPES}
    txn_type_str = df_raw["txn_type"].astype(str).str.strip()
    is_invalid_type = ~txn_type_str.str.upper().isin(valid_types_upper)

    valid_channels_upper = {c.upper() for c in VALID_CHANNELS}
    channel_str = df_raw["channel"].astype(str).str.strip()
    is_invalid_channel = ~channel_str.str.upper().isin(valid_channels_upper)

    parsed_dates = pd.to_datetime(df_raw["txn_date"], errors="coerce")
    is_invalid_date = parsed_dates.isna()

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Transaction ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Transaction ID"),
        (is_orphan_account, "Referential Integrity", lambda i: f"Account ID {acc_id_numeric.loc[i]} not found in Curated Accounts"),
        (
            is_invalid_amount,
            "Domain Boundary Check",
            lambda i: f"Invalid Transaction Amount ({amount_dec.loc[i] if amount_dec.loc[i] is not None else df_raw['amount'].loc[i]})",
        ),
        (is_invalid_type, "Domain Boundary Check", lambda i: f"Invalid Transaction Type ({txn_type_str.loc[i]})"),
        (is_invalid_channel, "Domain Boundary Check", lambda i: f"Invalid Channel ({channel_str.loc[i]})"),
        (is_invalid_date, "Format Validation", lambda i: f"Invalid Date format ({df_raw['txn_date'].loc[i]})"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_transactions")
