import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.card_transaction_transform import transform_card_transactions
from utils.config import (
    CARD_TRANSACTIONS_BAD,
    CARD_TRANSACTIONS_CHUNKSIZE,
    CARD_TRANSACTIONS_CURATED,
    CARD_TRANSACTIONS_RAW,
    CARDS_CURATED,
)
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.card_transaction_validation import validate_card_transactions

logger = get_logger("process_card_transactions")


def run_card_transactions_pipeline(
    raw_path: str = CARD_TRANSACTIONS_RAW,
    cards_curated_path: str = CARDS_CURATED,
    curated_path: str = CARD_TRANSACTIONS_CURATED,
    bad_path: str = CARD_TRANSACTIONS_BAD,
    chunksize: int = CARD_TRANSACTIONS_CHUNKSIZE,
):
    return run_entity_pipeline(
        pipeline_name="process_card_transactions",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_card_transactions,
        transform_fn=transform_card_transactions,
        logger=logger,
        parent_refs=[(cards_curated_path, "card_id", "Please run process_cards.py first!")],
        dtype={"amount": str},
        chunksize=chunksize,
        pk_col="card_txn_id",
    )


if __name__ == "__main__":
    run_card_transactions_pipeline()
