import pandas as pd
from typing import Tuple, Set

from utils.config import VALID_TICKET_STATUSES
from validation.dlq import split_and_annotate_dlq


def validate_support_tickets(df_raw: pd.DataFrame, valid_customer_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates support_tickets dataset:
    - ticket_id is not null and unique
    - customer_id exists in curated customers
    - issue_type is non-empty
    - status in valid statuses
    - date_opened and date_resolved are valid dates; date_resolved >= date_opened
    - satisfaction_score between 1 and 5
    """
    is_missing_id = df_raw["ticket_id"].isna() | (df_raw["ticket_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["ticket_id"], keep=False)

    cust_id_numeric = pd.to_numeric(df_raw["customer_id"], errors="coerce")
    is_orphan_customer = ~cust_id_numeric.isin(valid_customer_ids)

    is_missing_issue = df_raw["issue_type"].isna() | (df_raw["issue_type"].astype(str).str.strip() == "")

    status_str = df_raw["status"].astype(str).str.strip()
    valid_status_upper = {s.upper() for s in VALID_TICKET_STATUSES}
    is_invalid_status = ~status_str.str.upper().isin(valid_status_upper)

    opened_parsed = pd.to_datetime(df_raw["date_opened"], errors="coerce")
    resolved_parsed = pd.to_datetime(df_raw["date_resolved"], errors="coerce")
    is_invalid_opened = opened_parsed.isna()
    is_chronology_error = (~opened_parsed.isna()) & (~resolved_parsed.isna()) & (resolved_parsed < opened_parsed)

    score_numeric = pd.to_numeric(df_raw["satisfaction_score"], errors="coerce")
    is_invalid_score = score_numeric.isna() | (score_numeric < 1) | (score_numeric > 5)

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Ticket ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Ticket ID"),
        (is_orphan_customer, "Referential Integrity", lambda i: f"Customer ID {cust_id_numeric.loc[i]} not found in Curated Customers"),
        (is_missing_issue, "Domain Boundary Check", "Missing Issue Type"),
        (is_invalid_status, "Domain Boundary Check", lambda i: f"Invalid Status ({status_str.loc[i]})"),
        (is_invalid_opened, "Format Validation", "Invalid Date Opened"),
        (is_chronology_error, "Chronological Logic", lambda i: f"Date resolved ({resolved_parsed.loc[i]}) before opened ({opened_parsed.loc[i]})"),
        (is_invalid_score, "Domain Boundary Check", lambda i: f"Invalid Satisfaction Score ({score_numeric.loc[i]})"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_support_tickets")
