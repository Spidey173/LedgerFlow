from unittest.mock import MagicMock

import pytest

import scripts.load_postgres as loader
from scripts.load_postgres import (
    build_constraints_and_indexes,
    create_shadow_schema_tables,
    drop_schema_cascade,
    swap_schemas_atomically,
)


def test_shadow_schema_tables_created_without_constraints():
    """Verify shadow schema drops/creates schema and creates bare tables without PK/FK constraints."""
    mock_cursor = MagicMock()
    tables = ["branches", "customers"]

    create_shadow_schema_tables(mock_cursor, "warehouse_build", tables)
    calls = [c[0][0] for c in mock_cursor.execute.call_args_list]

    assert calls[0] == "DROP SCHEMA IF EXISTS warehouse_build CASCADE;"
    assert calls[1] == "CREATE SCHEMA warehouse_build;"
    assert "CREATE TABLE warehouse_build.branches" in calls[2]
    assert "CREATE TABLE warehouse_build.customers" in calls[3]
    for ddl in calls[2:]:
        assert "PRIMARY KEY" not in ddl
        assert "REFERENCES" not in ddl


def test_post_load_constraints_indexes_and_not_valid_fks():
    """Verify PKs, indexes, FKs (NOT VALID then VALIDATE), and ANALYZE run in order."""
    mock_cursor = MagicMock()
    tables = ["branches", "employees"]

    build_constraints_and_indexes(mock_cursor, "warehouse_build", tables)
    calls = [c[0][0] for c in mock_cursor.execute.call_args_list]

    assert "ALTER TABLE warehouse_build.branches ADD PRIMARY KEY (branch_id);" in calls
    assert "ALTER TABLE warehouse_build.employees ADD PRIMARY KEY (employee_id);" in calls
    assert "CREATE INDEX idx_employees_branch_id ON warehouse_build.employees (branch_id);" in calls

    fk_add_idx = next(
        i for i, sql in enumerate(calls) if "ADD CONSTRAINT fk_employees_branch" in sql and "NOT VALID" in sql
    )
    fk_val_idx = next(i for i, sql in enumerate(calls) if "VALIDATE CONSTRAINT fk_employees_branch" in sql)
    assert fk_add_idx < fk_val_idx
    assert "ANALYZE warehouse_build.branches;" in calls
    assert "ANALYZE warehouse_build.employees;" in calls


def test_atomic_schema_swap_renames_existing_and_build_schemas():
    """Verify ALTER SCHEMA RENAME swaps live -> old and build -> live inside one transaction."""
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = [True]

    swap_schemas_atomically(mock_cursor, "warehouse", "warehouse_build", "warehouse_old")
    calls = [c[0][0] for c in mock_cursor.execute.call_args_list]

    assert calls[1] == "ALTER SCHEMA warehouse RENAME TO warehouse_old;"
    assert calls[2] == "ALTER SCHEMA warehouse_build RENAME TO warehouse;"

    # First-ever load when live schema does not exist yet
    mock_cursor.reset_mock()
    mock_cursor.fetchone.return_value = [False]
    swap_schemas_atomically(mock_cursor, "warehouse", "warehouse_build", "warehouse_old")
    first_calls = [c[0][0] for c in mock_cursor.execute.call_args_list]
    assert first_calls[1] == "ALTER SCHEMA warehouse_build RENAME TO warehouse;"

    mock_cursor.reset_mock()
    drop_schema_cascade(mock_cursor, "warehouse_old")
    assert mock_cursor.execute.call_args_list[0][0][0] == "DROP SCHEMA IF EXISTS warehouse_old CASCADE;"


def test_concurrent_run_prevention_via_advisory_lock(monkeypatch):
    """Verify that if an advisory lock cannot be acquired, the loader aborts immediately."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value = mock_cursor

    mock_cursor.fetchone.return_value = [False]
    monkeypatch.setattr(loader, "get_connection", lambda: mock_conn)
    monkeypatch.setattr(loader, "validate_db_credentials", lambda raise_on_missing=True: True)
    monkeypatch.setattr(loader.os.path, "exists", lambda p: True)

    with pytest.raises(RuntimeError) as exc_info:
        loader.load_all_curated_data()

    assert "Another pipeline refresh operation is currently in progress" in str(exc_info.value)
    assert mock_conn.rollback.call_count >= 1
