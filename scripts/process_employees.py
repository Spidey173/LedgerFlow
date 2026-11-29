import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformation.employee_transform import transform_employees
from utils.config import BRANCHES_CURATED, EMPLOYEES_BAD, EMPLOYEES_CURATED, EMPLOYEES_RAW
from utils.logger import get_logger
from utils.pipeline_runner import run_entity_pipeline
from validation.employee_validation import validate_employees

logger = get_logger("process_employees")


def run_employees_pipeline(
    raw_path: str = EMPLOYEES_RAW,
    branches_curated_path: str = BRANCHES_CURATED,
    curated_path: str = EMPLOYEES_CURATED,
    bad_path: str = EMPLOYEES_BAD,
):
    return run_entity_pipeline(
        pipeline_name="process_employees",
        raw_path=raw_path,
        curated_path=curated_path,
        bad_path=bad_path,
        validate_fn=validate_employees,
        transform_fn=transform_employees,
        logger=logger,
        parent_refs=[(branches_curated_path, "branch_id", "Please run process_branches.py first!")],
        dtype={"salary": str},
    )


if __name__ == "__main__":
    run_employees_pipeline()
