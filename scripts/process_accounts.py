import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.account_transform import transform_accounts
from utils.config import ACCOUNTS_BAD, ACCOUNTS_CURATED, ACCOUNTS_RAW, BRANCHES_CURATED, CUSTOMERS_CURATED
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.account_validation import validate_accounts

logger = get_logger("process_accounts")


def run_accounts_pipeline(
    raw_path: str = ACCOUNTS_RAW,
    customers_curated_path: str = CUSTOMERS_CURATED,
    branches_curated_path: str = BRANCHES_CURATED,
    curated_path: str = ACCOUNTS_CURATED,
    bad_path: str = ACCOUNTS_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_accounts",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_accounts,
        transform_fn=transform_accounts,
        logger=logger,
        parent_refs=[
            (customers_curated_path, "customer_id", "Please run process_customers.py first!"),
            (branches_curated_path, "branch_id", "Please run process_branches.py first!"),
        ],
        dtype={"balance": str},
    )


if __name__ == "__main__":
    run_accounts_pipeline()
