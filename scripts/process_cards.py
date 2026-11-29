import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.card_transform import transform_cards
from utils.config import ACCOUNTS_CURATED, CARDS_BAD, CARDS_CURATED, CARDS_RAW, CUSTOMERS_CURATED
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.card_validation import validate_cards

logger = get_logger("process_cards")


def run_cards_pipeline(
    raw_path: str = CARDS_RAW,
    customers_curated_path: str = CUSTOMERS_CURATED,
    accounts_curated_path: str = ACCOUNTS_CURATED,
    curated_path: str = CARDS_CURATED,
    bad_path: str = CARDS_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_cards",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_cards,
        transform_fn=transform_cards,
        logger=logger,
        parent_refs=[
            (customers_curated_path, "customer_id", "Please run process_customers.py first!"),
            (accounts_curated_path, "account_id", "Please run process_accounts.py first!"),
        ],
        dtype={"credit_limit": str},
    )


if __name__ == "__main__":
    run_cards_pipeline()
