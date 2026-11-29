import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.branch_transform import transform_branches
from utils.config import BRANCHES_BAD, BRANCHES_CURATED, BRANCHES_RAW
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.branch_validation import validate_branches

logger = get_logger("process_branches")


def run_branches_pipeline(
    raw_path: str = BRANCHES_RAW,
    curated_path: str = BRANCHES_CURATED,
    bad_path: str = BRANCHES_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_branches",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_branches,
        transform_fn=transform_branches,
        logger=logger,
    )


if __name__ == "__main__":
    run_branches_pipeline()
