"""
backend/database.py
────────────────────
PostgreSQL connection pool.
Every router does:
    conn = get_conn()
    try:
        cur = conn.cursor()
        ...
        conn.commit()
    finally:
        release_conn(conn)

Uses psycopg2.extras.RealDictCursor so rows come back as dicts,
matching the existing Streamlit code's pattern.

Supports request-scoped connections via request.state (primary) and
contextvars (fallback for dependencies without request access) for
middleware that needs to set session variables (e.g., RLS tenant isolation).
"""
from __future__ import annotations

import contextvars
import logging
import threading

import psycopg2
import psycopg2.extras
import psycopg2.pool

from config import cfg

logger = logging.getLogger("uw_platform")

_pool: psycopg2.pool.ThreadedConnectionPool | None = None
_lock = threading.Lock()

# Context variable for request-scoped connection (fallback when request not available)
_request_conn: contextvars.ContextVar[psycopg2.extensions.connection | None] = contextvars.ContextVar(
    "_request_conn", default=None
)


def _init_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    with _lock:
        if _pool is None:
            # Use larger pool in test environment
            maxconn = cfg.db_pool_max_test if cfg.environment == "test" else cfg.db_pool_max
            _pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=cfg.db_pool_min,
                maxconn=maxconn,
                dsn=cfg.database_url,
                cursor_factory=psycopg2.extras.RealDictCursor,
            )
            logger.info(
                "DB pool created",
                extra={"min": cfg.db_pool_min, "max": maxconn, "env": cfg.environment},
            )
    return _pool


def get_conn(request=None) -> psycopg2.extensions.connection:
    """Borrow a connection from the pool.

    Priority:
    1. Request-scoped connection on request.state (set by middleware)
    2. Request-scoped connection in context variable (fallback for dependencies)
    3. New connection from pool
    """
    # 1. Check request.state (primary - set by middleware)
    if request is not None:
        req_conn = getattr(request.state, "db_conn", None)
        if req_conn is not None and not req_conn.closed:
            return req_conn

    # 2. Check context variable (fallback for dependencies without request)
    req_conn = _request_conn.get()
    if req_conn is not None and not req_conn.closed:
        return req_conn

    # 3. Get new connection from pool
    pool = _pool or _init_pool()
    conn = pool.getconn()
    conn.autocommit = False
    return conn


def set_request_conn(request, conn: psycopg2.extensions.connection) -> contextvars.Token:
    """Set the request-scoped connection on request.state and context variable.

    Returns a token for resetting the context variable.
    """
    request.state.db_conn = conn
    return _request_conn.set(conn)


def clear_request_conn(request, token: contextvars.Token | None = None) -> None:
    """Clear the request-scoped connection from request.state and context variable."""
    if hasattr(request.state, "db_conn"):
        del request.state.db_conn
    if token is not None:
        _request_conn.reset(token)


def release_conn(conn: psycopg2.extensions.connection, request=None) -> None:
    """Return a connection to the pool.  Always call in a finally block.

    If a request object is provided, don't release request-scoped connections
    (middleware manages them).
    """
    # Don't release request-scoped connections here - middleware manages them
    if request is not None:
        req_conn = getattr(request.state, "db_conn", None)
        if req_conn is conn:
            return

    # Also check context variable
    req_conn = _request_conn.get()
    if req_conn is conn:
        return

    if _pool and conn:
        try:
            # Read-only and rejected requests must not retain locks/transactions.
            if not conn.closed:
                conn.rollback()
            _pool.putconn(conn)
        except Exception as exc:
            logger.warning("release_conn failed", exc_info=exc)


def close_pool() -> None:
    """Called on app shutdown."""
    global _pool
    if _pool:
        _pool.closeall()
        _pool = None
        logger.info("DB pool closed")


def health_check() -> bool:
    """Returns True if the DB is reachable."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        release_conn(conn)
        return True
    except Exception as exc:
        logger.error("DB health check failed", exc_info=exc)
        return False