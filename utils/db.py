"""Shared PostgreSQL connection helpers and thread-safe connection pooling."""

from contextlib import contextmanager
import os
import threading
from typing import Optional

try:
    import psycopg2
    from psycopg2 import sql
    from psycopg2.pool import ThreadedConnectionPool
    PSYCOPG2_AVAILABLE = True
except ImportError:
    psycopg2 = None
    sql = None
    ThreadedConnectionPool = None
    PSYCOPG2_AVAILABLE = False

import utils.config as app_config

_db_pool = None
_db_pool_lock = threading.Lock()


def _get_target_schema() -> str:
    return os.getenv("DB_SCHEMA") or getattr(app_config, "DB_SCHEMA", "warehouse")


def _apply_search_path(conn, schema: str) -> None:
    """Set search_path post-connect using safe psycopg2.sql.Identifier composition."""
    try:
        prev_autocommit = conn.autocommit
        conn.autocommit = True
        with conn.cursor() as cur:
            query = sql.SQL("SET search_path TO {}, public").format(
                sql.Identifier(schema)
            )
            cur.execute(query)
        conn.autocommit = prev_autocommit
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass


class _PooledConnectionProxy:
    """
    Wraps a psycopg2 connection checked out from a ThreadedConnectionPool so that
    calling ``close()`` (e.g. via ``managed_cursor``) safely resets transaction state
    and returns the connection to the pool instead of tearing down the TCP socket.
    """

    def __init__(self, pool, conn):
        self._pool = pool
        self._conn = conn
        self._returned = False

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        if self._returned:
            return
        self._returned = True
        discard = bool(getattr(self._conn, "closed", False))
        if not discard:
            try:
                self._conn.rollback()
            except Exception:
                discard = True
        try:
            self._pool.putconn(self._conn, close=discard)
        except Exception:
            try:
                self._conn.close()
            except Exception:
                pass


@contextmanager
def managed_cursor(conn):
    """Yield a cursor and guarantee cursor-then-connection cleanup without masking errors."""
    cursor = None
    try:
        cursor = conn.cursor()
        yield cursor
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        try:
            conn.close()
        except Exception:
            pass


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

    schema = _get_target_schema()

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
    _apply_search_path(conn, schema)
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


def init_pg_pool(
    minconn: int = 1,
    maxconn: int = 10,
    cursor_factory=None,
    connect_timeout: int = 3,
    logger=None,
):
    """Initialize a shared ThreadedConnectionPool if DB credentials are configured."""
    global _db_pool
    if not PSYCOPG2_AVAILABLE or ThreadedConnectionPool is None:
        return None

    db_url = os.getenv("DATABASE_URL") or app_config.DATABASE_URL
    if not db_url and not app_config.DB_PASSWORD and not os.getenv("DB_PASSWORD"):
        return None

    with _db_pool_lock:
        if _db_pool is not None and not getattr(_db_pool, "closed", False):
            return _db_pool

        kwargs = {}
        if cursor_factory is not None:
            kwargs["cursor_factory"] = cursor_factory
        timeout = 5 if db_url else connect_timeout
        kwargs["connect_timeout"] = timeout

        try:
            if db_url:
                _db_pool = ThreadedConnectionPool(minconn, maxconn, dsn=db_url, **kwargs)
            else:
                _db_pool = ThreadedConnectionPool(
                    minconn,
                    maxconn,
                    host=app_config.DB_HOST,
                    port=app_config.DB_PORT,
                    dbname=app_config.DB_NAME,
                    user=app_config.DB_USER,
                    password=app_config.DB_PASSWORD,
                    **kwargs,
                )
            return _db_pool
        except Exception as exc:
            if logger is not None:
                logger.warning(f"Database connection pool initialization failed: {exc}")
            _db_pool = None
            return None


def get_pooled_connection(
    cursor_factory=None,
    connect_timeout: int = 3,
    logger=None,
):
    """
    Check out a PostgreSQL connection from the shared ThreadedConnectionPool,
    initializing the pool lazily if needed. Returns a proxy whose ``close()``
    returns the connection cleanly to the pool, or None if unavailable.
    """
    if not PSYCOPG2_AVAILABLE:
        return None

    pool = _db_pool
    if pool is None or getattr(pool, "closed", False):
        pool = init_pg_pool(
            cursor_factory=cursor_factory,
            connect_timeout=connect_timeout,
            logger=logger,
        )
    if pool is None:
        return None

    try:
        conn = pool.getconn()
        if getattr(conn, "closed", False):
            pool.putconn(conn, close=True)
            conn = pool.getconn()
        _apply_search_path(conn, _get_target_schema())
        return _PooledConnectionProxy(pool, conn)
    except Exception as exc:
        if logger is not None:
            logger.warning(f"Failed to acquire pooled database connection: {exc}")
        return None


def close_pg_pool() -> None:
    """Close all connections in the shared pool during application shutdown."""
    global _db_pool
    with _db_pool_lock:
        if _db_pool is not None:
            try:
                _db_pool.closeall()
            except Exception:
                pass
            _db_pool = None
