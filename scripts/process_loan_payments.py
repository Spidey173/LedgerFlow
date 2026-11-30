import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.loan_payment_transform import transform_loan_payments
from utils.config import (
    LOAN_PAYMENTS_BAD,
    LOAN_PAYMENTS_CHUNKSIZE,
    LOAN_PAYMENTS_CURATED,
    LOAN_PAYMENTS_RAW,
    LOANS_CURATED,
)
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.loan_payment_validation import validate_loan_payments

logger = get_logger("process_loan_payments")


def run_loan_payments_pipeline(
    raw_path: str = LOAN_PAYMENTS_RAW,
    loans_curated_path: str = LOANS_CURATED,
    curated_path: str = LOAN_PAYMENTS_CURATED,
    bad_path: str = LOAN_PAYMENTS_BAD,
    chunksize: int = LOAN_PAYMENTS_CHUNKSIZE,
):
    return run_entity_pipeline(
        pipeline_name="process_loan_payments",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_loan_payments,
        transform_fn=transform_loan_payments,
        logger=logger,
        parent_refs=[(loans_curated_path, "loan_id", "Please run process_loans.py first!")],
        dtype={
            "amount_paid": str,
            "principal_component": str,
            "interest_component": str,
        },
        chunksize=chunksize,
        pk_col="payment_id",
    )


if __name__ == "__main__":
    run_loan_payments_pipeline()
