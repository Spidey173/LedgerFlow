import pandas as pd
from typing import Tuple, Set

from utils.money import ZERO, parse_decimal_series
from validation.dlq import split_and_annotate_dlq


def validate_card_transactions(df_raw: pd.DataFrame, valid_card_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates card_transactions dataframe:
    1. Primary Key: card_txn_id is not null and unique.
    2. Referential Integrity: card_id exists in curated cards.
    3. Amount: Decimal and strictly positive (> 0).
    4. Merchant Category: non-empty string.
    5. Date: valid parseable date.
    6. Fraud Flag: binary (0 or 1).

    Returns: (good_df, bad_df with rejection_reason, validation_stage, pipeline_name, processed_at)
    """
    is_missing_id = df_raw["card_txn_id"].isna() | (df_raw["card_txn_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["card_txn_id"], keep=False)

    card_id_numeric = pd.to_numeric(df_raw["card_id"], errors="coerce")
    is_orphan_card = ~card_id_numeric.isin(valid_card_ids)

    amount_dec = parse_decimal_series(df_raw["amount"])
    is_invalid_amount = amount_dec.map(lambda d: d is None or d <= ZERO)

    is_invalid_merchant = df_raw["merchant_category"].isna() | (df_raw["merchant_category"].astype(str).str.strip() == "")

    date_parsed = pd.to_datetime(df_raw["txn_date"], errors="coerce")
    is_invalid_date = date_parsed.isna()

    fraud_numeric = pd.to_numeric(df_raw["is_fraud"], errors="coerce")
    is_invalid_fraud = fraud_numeric.isna() | (~fraud_numeric.isin([0, 1]))

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Card Txn ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Card Txn ID"),
        (is_orphan_card, "Referential Integrity", lambda i: f"Card ID {card_id_numeric.loc[i]} not found in Curated Cards"),
        (
            is_invalid_amount,
            "Domain Boundary Check",
            lambda i: f"Invalid Transaction Amount ({amount_dec.loc[i] if amount_dec.loc[i] is not None else df_raw['amount'].loc[i]})",
        ),
        (is_invalid_merchant, "Domain Boundary Check", "Missing Merchant Category"),
        (is_invalid_date, "Format Validation", lambda i: f"Invalid Txn Date ({df_raw['txn_date'].loc[i]})"),
        (is_invalid_fraud, "Domain Boundary Check", lambda i: f"Invalid Fraud Flag ({df_raw['is_fraud'].loc[i]})"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_card_transactions")
