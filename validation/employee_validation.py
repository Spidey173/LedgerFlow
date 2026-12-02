import pandas as pd
from typing import Tuple, Set

from utils.config import VALID_EMPLOYEE_ROLES
from utils.money import ZERO, parse_decimal_series
from validation.dlq import split_and_annotate_dlq


def validate_employees(df_raw: pd.DataFrame, valid_branch_ids: Set[int]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validates employees dataset:
    - employee_id is not null and unique
    - branch_id exists in curated branches
    - role in valid roles
    - salary is Decimal and > 0
    - hire_date is valid date
    """
    is_missing_id = df_raw["employee_id"].isna() | (df_raw["employee_id"].astype(str).str.strip() == "")
    is_duplicate_id = df_raw.duplicated(subset=["employee_id"], keep=False)

    branch_id_numeric = pd.to_numeric(df_raw["branch_id"], errors="coerce")
    is_orphan_branch = ~branch_id_numeric.isin(valid_branch_ids)

    role_str = df_raw["role"].astype(str).str.strip()
    valid_roles_upper = {r.upper() for r in VALID_EMPLOYEE_ROLES}
    is_invalid_role = ~role_str.str.upper().isin(valid_roles_upper)

    salary_dec = parse_decimal_series(df_raw["salary"])
    is_invalid_salary = salary_dec.map(lambda d: d is None or d <= ZERO)

    is_invalid_date = pd.to_datetime(df_raw["hire_date"], errors="coerce").isna()

    rules = [
        (is_missing_id, "Schema Integrity", "Missing Employee ID"),
        (is_duplicate_id, "Primary Key Constraint", "Duplicate Employee ID"),
        (is_orphan_branch, "Referential Integrity", lambda i: f"Branch ID {branch_id_numeric.loc[i]} not found in Curated Branches"),
        (is_invalid_role, "Domain Boundary Check", lambda i: f"Invalid Employee Role ({role_str.loc[i]})"),
        (
            is_invalid_salary,
            "Domain Boundary Check",
            lambda i: f"Invalid Salary ({salary_dec.loc[i] if salary_dec.loc[i] is not None else df_raw['salary'].loc[i]})",
        ),
        (is_invalid_date, "Format Validation", "Invalid Hire Date"),
    ]
    return split_and_annotate_dlq(df_raw, rules, "process_employees")
