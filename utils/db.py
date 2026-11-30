"""Shared PostgreSQL connection helpers."""

import os
from typing import Optional

try:
    import psycopg2
    PSYCOPG2_AVAILABLE = True
except ImportError:
    psycopg2 = None
    PSYCOPG2_AVAILABLE = False

import utils.config as app_config


def create_pg_connection(
    cursor_factory=None,
    connect_timeout: Optional[int] = None,
    raise_on_missing: bool = True,
):
    """Create a PostgreSQL connection using DATABASE_URL or DB_* config, raising on error."""
    if not PSYCOPG2_AVAILABLE:
        raise RuntimeError("psycopg2 is not installed.")

    app_config.validate_db_credentials(raise_on_missing=raise_on_missing)
    kwargs = {}
    if cursor_factory is not None:
        kwargs["cursor_factory"] = cursor_factory

    schema = os.getenv("DB_SCHEMA") or getattr(app_config, "DB_SCHEMA", "warehouse")

    db_url = os.getenv("DATABASE_URL") or app_config.DATABASE_URL
    if db_url:
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        conn = psycopg2.connect(db_url, **kwargs)
    else:
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        conn = psycopg2.connect(
            host=app_config.DB_HOST,
            port=app_config.DB_PORT,
            dbname=app_config.DB_NAME,
            user=app_config.DB_USER,
            password=app_config.DB_PASSWORD,
            **kwargs,
        )

    # Set search_path post-connect so pooled hosts (Neon/Supabase PgBouncer) never reject startup options
    try:
        prev_autocommit = conn.autocommit
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(f"SET search_path TO {schema}, public;")
        conn.autocommit = prev_autocommit
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass

    return conn


def try_pg_connection(
    cursor_factory=None,
    connect_timeout: int = 3,
    logger=None,
):
    """Attempt a PostgreSQL connection, returning None if unconfigured or unreachable."""
    if not PSYCOPG2_AVAILABLE:
        return None
    db_url = os.getenv("DATABASE_URL") or app_config.DATABASE_URL
    if not db_url and not app_config.DB_PASSWORD and not os.getenv("DB_PASSWORD"):
        return None
    try:
        timeout = 5 if db_url else connect_timeout
        return create_pg_connection(
            cursor_factory=cursor_factory,
            connect_timeout=timeout,
            raise_on_missing=False,
        )
    except Exception as exc:
        if logger is not None:
            logger.warning(f"Database connection attempt failed: {exc}")
        return None

