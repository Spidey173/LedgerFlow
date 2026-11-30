import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.transaction_transform import transform_transactions
from utils.config import (
    ACCOUNTS_CURATED,
    TRANSACTIONS_BAD,
    TRANSACTIONS_CHUNKSIZE,
    TRANSACTIONS_CURATED,
    TRANSACTIONS_RAW,
)
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.transaction_validation import validate_transactions

logger = get_logger("process_transactions")


def run_transactions_pipeline(
    raw_path: str = TRANSACTIONS_RAW,
    accounts_curated_path: str = ACCOUNTS_CURATED,
    curated_path: str = TRANSACTIONS_CURATED,
    bad_path: str = TRANSACTIONS_BAD,
    chunksize: int = TRANSACTIONS_CHUNKSIZE,
):
    return run_entity_pipeline(
        pipeline_name="process_transactions",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_transactions,
        transform_fn=transform_transactions,
        logger=logger,
        parent_refs=[(accounts_curated_path, "account_id", "Please run process_accounts.py first!")],
        dtype={"amount": str},
        chunksize=chunksize,
        pk_col="transaction_id",
    )


if __name__ == "__main__":
    run_transactions_pipeline()
