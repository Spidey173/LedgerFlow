from unittest.mock import MagicMock

from psycopg2 import sql
import pytest

import scripts.load_postgres as loader
from scripts.load_postgres import (
    _materialize_analytics_in_schema,
    build_constraints_and_indexes,
    create_shadow_schema_tables,
    drop_schema_cascade,
    swap_schemas_atomically,
)


def _render_sql(stmt) -> str:
    """Render a psycopg2.sql.Composable (or plain str) into a comparable string without a live DB."""
    if isinstance(stmt, str):
        return stmt
    if isinstance(stmt, sql.Identifier):
        escaped = stmt.string.replace('"', '""')
        return f'"{escaped}"'
    if isinstance(stmt, sql.SQL):
        return stmt.string
    if isinstance(stmt, sql.Composed):
        return "".join(_render_sql(part) for part in stmt)
    return str(stmt)


def test_shadow_schema_tables_created_without_constraints():
    """Verify shadow schema drops/creates schema and creates bare tables without PK/FK constraints using sql.Identifier."""
    mock_cursor = MagicMock()
    tables = ["branches", "customers"]

    create_shadow_schema_tables(mock_cursor, "warehouse_build", tables)
    raw_calls = [c[0][0] for c in mock_cursor.execute.call_args_list]
    assert all(isinstance(q, sql.Composed) for q in raw_calls)
    calls = [_render_sql(q) for q in raw_calls]

    assert calls[0] == 'DROP SCHEMA IF EXISTS "warehouse_build" CASCADE;'
    assert calls[1] == 'CREATE SCHEMA "warehouse_build";'
    assert 'CREATE TABLE "warehouse_build"."branches"' in calls[2]
    assert 'CREATE TABLE "warehouse_build"."customers"' in calls[3]
    for ddl in calls[2:]:
        assert "PRIMARY KEY" not in ddl
        assert "REFERENCES" not in ddl


def test_post_load_constraints_indexes_and_not_valid_fks():
    """Verify PKs, indexes, FKs (NOT VALID then VALIDATE), and ANALYZE run in order with safe SQL identifiers."""
    mock_cursor = MagicMock()
    tables = ["branches", "employees"]

    build_constraints_and_indexes(mock_cursor, "warehouse_build", tables)
    raw_calls = [c[0][0] for c in mock_cursor.execute.call_args_list]
    assert all(isinstance(q, sql.Composed) for q in raw_calls)
    calls = [_render_sql(q) for q in raw_calls]

    assert 'ALTER TABLE "warehouse_build"."branches" ADD PRIMARY KEY ("branch_id");' in calls
    assert 'ALTER TABLE "warehouse_build"."employees" ADD PRIMARY KEY ("employee_id");' in calls
    assert 'CREATE INDEX "idx_employees_branch_id" ON "warehouse_build"."employees" ("branch_id");' in calls

    fk_add_idx = next(
        i for i, stmt in enumerate(calls) if 'ADD CONSTRAINT "fk_employees_branch"' in stmt and "NOT VALID" in stmt
    )
    fk_val_idx = next(
        i for i, stmt in enumerate(calls) if 'VALIDATE CONSTRAINT "fk_employees_branch"' in stmt
    )
    assert fk_add_idx < fk_val_idx
    assert 'ANALYZE "warehouse_build"."branches";' in calls
    assert 'ANALYZE "warehouse_build"."employees";' in calls


def test_atomic_schema_swap_renames_existing_and_build_schemas():
    """Verify ALTER SCHEMA RENAME swaps live -> old and build -> live inside one transaction using sql.Identifier."""
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = [True]

    swap_schemas_atomically(mock_cursor, "warehouse", "warehouse_build", "warehouse_old")
    raw_calls = [c[0][0] for c in mock_cursor.execute.call_args_list]
    assert isinstance(raw_calls[1], sql.Composed)
    assert isinstance(raw_calls[2], sql.Composed)
    calls = [_render_sql(q) for q in raw_calls]

    assert calls[1] == 'ALTER SCHEMA "warehouse" RENAME TO "warehouse_old";'
    assert calls[2] == 'ALTER SCHEMA "warehouse_build" RENAME TO "warehouse";'

    # First-ever load when live schema does not exist yet
    mock_cursor.reset_mock()
    mock_cursor.fetchone.return_value = [False]
    swap_schemas_atomically(mock_cursor, "warehouse", "warehouse_build", "warehouse_old")
    first_calls = [_render_sql(c[0][0]) for c in mock_cursor.execute.call_args_list]
    assert first_calls[1] == 'ALTER SCHEMA "warehouse_build" RENAME TO "warehouse";'

    mock_cursor.reset_mock()
    drop_schema_cascade(mock_cursor, "warehouse_old")
    drop_stmt = mock_cursor.execute.call_args_list[0][0][0]
    assert isinstance(drop_stmt, sql.Composed)
    assert _render_sql(drop_stmt) == 'DROP SCHEMA IF EXISTS "warehouse_old" CASCADE;'


def test_loader_sql_quotes_special_character_schema_names():
    """Verify CLI-provided schema names with special characters are safely quoted via sql.Identifier."""
    mock_cursor = MagicMock()
    evil_schema = 'my"schema; DROP TABLE x'

    drop_schema_cascade(mock_cursor, evil_schema)
    drop_stmt = mock_cursor.execute.call_args_list[0][0][0]
    assert isinstance(drop_stmt, sql.Composed)
    assert _render_sql(drop_stmt) == 'DROP SCHEMA IF EXISTS "my""schema; DROP TABLE x" CASCADE;'

    mock_cursor.reset_mock()
    _materialize_analytics_in_schema(mock_cursor, evil_schema)
    search_path_stmt = mock_cursor.execute.call_args_list[0][0][0]
    assert isinstance(search_path_stmt, sql.Composed)
    assert _render_sql(search_path_stmt) == 'SET LOCAL search_path TO "my""schema; DROP TABLE x", public;'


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


def test_load_all_curated_data_missing_csv_never_opens_db_connection(monkeypatch):
    """Verify missing curated CSV fails immediately before get_connection() is ever called."""
    get_conn_mock = MagicMock()
    monkeypatch.setattr(loader, "get_connection", get_conn_mock)
    monkeypatch.setattr(loader.os.path, "exists", lambda p: "loans.csv" not in p)

    with pytest.raises(FileNotFoundError, match="loans"):
        loader.load_all_curated_data()

    get_conn_mock.assert_not_called()


def test_load_all_curated_data_closes_cursor_and_connection_on_failure(monkeypatch):
    """Verify cursor and connection are closed even when cursor() or DB operations fail."""
    # Case 1: conn.cursor() itself raises
    mock_conn = MagicMock()
    mock_conn.cursor.side_effect = RuntimeError("cursor init failed")
    monkeypatch.setattr(loader, "get_connection", lambda: mock_conn)
    monkeypatch.setattr(loader.os.path, "exists", lambda p: True)

    with pytest.raises(RuntimeError, match="cursor init failed"):
        loader.load_all_curated_data()

    mock_conn.rollback.assert_called_once()
    mock_conn.close.assert_called_once()

    # Case 2: mid-load DB failure closes both cursor and connection
    mock_conn2 = MagicMock()
    mock_cur2 = MagicMock()
    mock_conn2.cursor.return_value = mock_cur2
    mock_cur2.fetchone.return_value = [True]
    mock_cur2.execute.side_effect = [None, RuntimeError("drop failed"), None]
    monkeypatch.setattr(loader, "get_connection", lambda: mock_conn2)

    with pytest.raises(RuntimeError, match="drop failed"):
        loader.load_all_curated_data()

    mock_cur2.close.assert_called_once()
    mock_conn2.close.assert_called_once()

