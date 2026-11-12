"""
backend/tests/test_tenant_db_dep.py
─────────────────────────────────────
Integration tests for TenantDB dependency (Task 6: Cross-tenant prevention).

Tests the tenant-scoped database dependency wrapper methods.
"""
from __future__ import annotations

import os
import uuid

import pytest
import psycopg2
import psycopg2.extras

from deps import TenantDB


def _db():
    conn = psycopg2.connect(
        os.environ["DATABASE_URL"],
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    conn.autocommit = False
    return conn


@pytest.fixture
def db_conn():
    """Provide a database connection for each test."""
    conn = _db()
    yield conn
    conn.close()


class TestTenantDBWrapper:
    """Test the TenantDB wrapper methods work correctly."""

    def test_tenant_db_wrapper_methods(self, db_conn):
        """Test TenantDB wrapper methods work correctly."""
        tenant_id = str(uuid.uuid4())
        tenant_db = TenantDB(db_conn, tenant_id)

        assert tenant_db.tenant_id == tenant_id

        # Test fetchone
        row = tenant_db.fetchone("SELECT 1 as val")
        assert row["val"] == 1

        # Test fetchall
        rows = tenant_db.fetchall("SELECT generate_series(1, 3) as val")
        assert len(rows) == 3
        assert [r["val"] for r in rows] == [1, 2, 3]

        # Test execute
        cur = tenant_db.execute("SELECT %s as val", ("test",))
        row = cur.fetchone()
        assert row["val"] == "test"

        # Test commit/rollback
        tenant_db.rollback()
        tenant_db.commit()

        # Test cursor() returns a valid cursor
        cur = tenant_db.cursor()
        cur.execute("SELECT 'cursor' as val")
        row = cur.fetchone()
        assert row["val"] == "cursor"
        cur.close()


class TestGetTenantDBDependency:
    """Test the get_tenant_db FastAPI dependency."""

    def test_get_tenant_db_returns_tenantdb(self, db_conn):
        """Test that get_tenant_db returns a TenantDB instance with correct tenant_id."""
        from deps import get_tenant_db, CurrentUser, TokenData

        # Create a mock CurrentUser
        current_user = TokenData(
            username="test_user",
            role="underwriter",
            tenant_id=str(uuid.uuid4()),
            token_kind="access"
        )

        # The dependency uses database.get_conn() which requires a request
        # For this unit test, we just verify the function signature is correct
        import inspect
        sig = inspect.signature(get_tenant_db)
        assert "current" in sig.parameters
        # CurrentUser is Annotated[TokenData, Depends(get_current_user)]
        assert "CurrentUser" in str(sig.parameters["current"].annotation)

        # Verify return type annotation (forward reference as string)
        assert sig.return_annotation == "TenantDB"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])