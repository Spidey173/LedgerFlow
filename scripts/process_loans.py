import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.loan_transform import transform_loans
from utils.config import BRANCHES_CURATED, CUSTOMERS_CURATED, LOANS_BAD, LOANS_CURATED, LOANS_RAW
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.loan_validation import validate_loans

logger = get_logger("process_loans")


def run_loans_pipeline(
    raw_path: str = LOANS_RAW,
    customers_curated_path: str = CUSTOMERS_CURATED,
    branches_curated_path: str = BRANCHES_CURATED,
    curated_path: str = LOANS_CURATED,
    bad_path: str = LOANS_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_loans",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_loans,
        transform_fn=transform_loans,
        logger=logger,
        parent_refs=[
            (customers_curated_path, "customer_id", "Please run process_customers.py first!"),
            (branches_curated_path, "branch_id", "Please run process_branches.py first!"),
        ],
        dtype={"loan_amount": str, "interest_rate": str},
    )


if __name__ == "__main__":
    run_loans_pipeline()
