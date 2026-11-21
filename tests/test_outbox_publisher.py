"""Tests for outbox publisher script."""
import pytest
import os
import sys
import uuid

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')

DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000001"


def _get_test_conn():
    """Get a test connection from the pool (like the API uses)."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    return conn, release


def test_publisher_processes_events():
    """Publisher script processes pending outbox events."""
    from backend.services.outbox import enqueue_outbox_event, publish_outbox_events
    from backend.database import get_conn, release_conn
    import uuid

    # Use unique keys to avoid conflicts with other test runs
    unique_suffix = uuid.uuid4().hex[:8]

    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))

        # Add test events
        for i in range(3):
            enqueue_outbox_event(conn, DEMO_TENANT_ID, "case", str(uuid.uuid4()),
                               "case.referred", {"test": i}, f"case:referred:test-{unique_suffix}-{i}")
        conn.commit()

        # Run publisher (processes ALL pending events, not just ours)
        publish_outbox_events(max_batch=10)

        # Verify all completed
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("SELECT COUNT(*) as cnt FROM outbox WHERE idempotency_key LIKE %s", (f"%test-{unique_suffix}%",))
            assert cur.fetchone()['cnt'] == 3
            cur.execute("SELECT COUNT(*) as cnt FROM outbox WHERE idempotency_key LIKE %s AND status = 'completed'", (f"%test-{unique_suffix}%",))
            assert cur.fetchone()['cnt'] == 3
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])