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

Also provides SQLAlchemy async engine and session for new routers.
"""
from __future__ import annotations

import contextvars
import logging
import threading
from typing import AsyncGenerator

import psycopg2
import psycopg2.extras
import psycopg2.pool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.config import cfg

logger = logging.getLogger("uw_platform")

_pool: psycopg2.pool.ThreadedConnectionPool | None = None
_lock = threading.Lock()

# Context variable for request-scoped connection (fallback when request not available)
_request_conn: contextvars.ContextVar[psycopg2.extensions.connection | None] = contextvars.ContextVar(
    "_request_conn", default=None
)

# SQLAlchemy async engine and session factory
_async_engine = None
_async_session_factory = None


def _get_async_engine():
    """Get or create the SQLAlchemy async engine."""
    global _async_engine
    if _async_engine is None:
        # Convert postgresql:// to postgresql+asyncpg://
        dsn = cfg.database_url
        if dsn.startswith("postgresql://"):
            dsn = dsn.replace("postgresql://", "postgresql+asyncpg://", 1)
        _async_engine = create_async_engine(
            dsn,
            echo=False,
            poolclass=NullPool,  # Use NullPool for async; connection pooling handled by psycopg2
        )
        logger.info("SQLAlchemy async engine created")
    return _async_engine


def _get_async_session_factory():
    """Get or create the SQLAlchemy async session factory."""
    global _async_session_factory
    if _async_session_factory is None:
        _async_session_factory = async_sessionmaker(
            _get_async_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that provides an AsyncSession."""
    factory = _get_async_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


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


def get_conn(request=None, *, use_request_conn: bool = True) -> psycopg2.extensions.connection:
    """Borrow a connection from the pool.

    Priority:
    1. Request-scoped connection on request.state (set by middleware)
    2. Request-scoped connection in context variable (fallback for dependencies)
    3. New connection from pool

    Args:
        request: FastAPI request object (optional)
        use_request_conn: If False, skip request-scoped connections and get a fresh one from pool.
                         Use for background tasks or dependency resolution that shouldn't
                         share the request's transaction.
    """
    # 1. Check request.state (primary - set by middleware)
    if use_request_conn and request is not None:
        req_conn = getattr(request.state, "db_conn", None)
        if req_conn is not None and not req_conn.closed:
            return req_conn

    # 2. Check context variable (fallback for dependencies without request)
    if use_request_conn:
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
    # Always reset the context variable to avoid stale connections leaking across requests.
    # If token is provided, use it for precise reset. Otherwise, set to None directly.
    if token is not None:
        _request_conn.reset(token)
    else:
        # Fallback: directly set to None. This handles cases where set_request_conn
        # wasn't called (exception before it) but context var has stale value.
        _request_conn.set(None)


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
                try:
                    conn.rollback()
                except Exception:
                    # If rollback fails (e.g., aborted transaction), the connection
                    # is in an unusable state. Close it instead of returning to pool.
                    try:
                        conn.close()
                    except Exception:
                        pass
                    return
            _pool.putconn(conn)
        except Exception as exc:
            logger.warning("release_conn failed", exc_info=exc)
            # Ensure connection is closed on any other failure
            try:
                if conn and not conn.closed:
                    conn.close()
            except Exception:
                pass


def close_pool() -> None:
    """Called on app shutdown."""
    global _pool
    if _pool:
        _pool.closeall()
        _pool = None
        logger.info("DB pool closed")


def health_check() -> bool:
    """Returns True if the DB is reachable."""
    conn = None
    try:
        # Use fresh connection (not request-scoped) to avoid context variable leaks
        # from previous requests in the same async task.
        conn = get_conn(use_request_conn=False)
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        release_conn(conn)
        conn = None  # Mark as released
        return True
    except Exception as exc:
        logger.error("DB health check failed", exc_info=exc)
        return False
    finally:
        if conn is not None:
            release_conn(conn)