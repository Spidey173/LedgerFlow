import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.support_ticket_transform import transform_support_tickets
from utils.config import (
    CUSTOMERS_CURATED,
    SUPPORT_TICKETS_BAD,
    SUPPORT_TICKETS_CURATED,
    SUPPORT_TICKETS_RAW,
)
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.support_ticket_validation import validate_support_tickets

logger = get_logger("process_support_tickets")


def run_support_tickets_pipeline(
    raw_path: str = SUPPORT_TICKETS_RAW,
    customers_curated_path: str = CUSTOMERS_CURATED,
    curated_path: str = SUPPORT_TICKETS_CURATED,
    bad_path: str = SUPPORT_TICKETS_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_support_tickets",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_support_tickets,
        transform_fn=transform_support_tickets,
        logger=logger,
        parent_refs=[(customers_curated_path, "customer_id", "Please run process_customers.py first!")],
    )


if __name__ == "__main__":
    run_support_tickets_pipeline()
