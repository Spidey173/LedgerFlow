import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.customer_transform import transform_customers
from utils.config import CUSTOMERS_BAD, CUSTOMERS_CURATED, CUSTOMERS_RAW
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.customer_validation import validate_customers

logger = get_logger("process_customers")


def run_customers_pipeline(
    raw_path: str = CUSTOMERS_RAW,
    curated_path: str = CUSTOMERS_CURATED,
    bad_path: str = CUSTOMERS_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_customers",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_customers,
        transform_fn=transform_customers,
        logger=logger,
        dtype={"annual_income": str},
    )


if __name__ == "__main__":
    run_customers_pipeline()
