"""
backend/services/outbox.py
──────────────────────────
Outbox pattern for reliable downstream message delivery.
"""
from __future__ import annotations
import json
import logging
from typing import Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Max retries before dead letter
MAX_RETRIES = 5
# Base retry delay in seconds (exponential backoff: base * 2^retry_count)
BASE_RETRY_DELAY = 60


def enqueue_outbox_event(
    conn,
    tenant_id: str,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict,
    idempotency_key: str
) -> str:
    """
    Insert an event into the outbox. Returns the outbox ID.
    Idempotent on (tenant_id, idempotency_key).
    """
    cur = conn.cursor()
    try:
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            INSERT INTO outbox (tenant_id, aggregate_type, aggregate_id, event_type, payload, idempotency_key)
            VALUES (%s::uuid, %s, %s::uuid, %s, %s::jsonb, %s)
            ON CONFLICT (tenant_id, idempotency_key) DO UPDATE SET
                payload = EXCLUDED.payload,
                event_type = EXCLUDED.event_type,
                aggregate_type = EXCLUDED.aggregate_type,
                aggregate_id = EXCLUDED.aggregate_id
            RETURNING id
        """, (tenant_id, aggregate_type, aggregate_id, event_type, json.dumps(payload), idempotency_key))
        row = cur.fetchone()
        cur.close()
        return str(row['id'])
    finally:
        pass  # conn released by caller


def _deliver_event(event: dict) -> bool:
    """
    Deliver a single outbox event to downstream systems.
    Returns True on success, False on failure.
    In production, this would call PAS, notification service, etc.
    """
    # This is a placeholder - real implementation would:
    # - Call PAS adapter for policy.created
    # - Call notification service for case.referred
    # - Call reinsurance service for reinsurance.referred
    # For now, simulate success
    logger.info(f"Delivering event: {event['event_type']} for {event['aggregate_type']}:{event['aggregate_id']}")
    return True


def publish_outbox_events(max_batch: int = 100) -> int:
    """
    Process pending outbox events. Marks completed on success,
    increments retry_count and schedules next retry on failure.
    Moves to dead_letter after MAX_RETRIES.
    Returns count of events processed.
    """
    from backend.database import get_conn, release_conn
    from datetime import timedelta

    conn, release = get_conn(), release_conn
    processed = 0
    try:
        cur = conn.cursor()
        # Fetch pending events across all tenants (cron job runs as superuser)
        cur.execute("""
            SELECT id, tenant_id, aggregate_type, aggregate_id, event_type, payload,
                   idempotency_key, retry_count
            FROM outbox
            WHERE status IN ('pending', 'processing')
              AND next_retry_at <= now()
            ORDER BY created_at
            LIMIT %s
            FOR UPDATE SKIP LOCKED
        """, (max_batch,))
        events = cur.fetchall()

        for event in events:
            event_id = event['id']
            tenant_id = str(event['tenant_id'])
            retry_count = event['retry_count']

            # Mark as processing
            cur.execute("""
                UPDATE outbox SET status = 'processing' WHERE id = %s
            """, (event_id,))

            try:
                # Set tenant context for RLS
                cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

                # Attempt delivery
                success = _deliver_event(dict(event))

                if success:
                    cur.execute("""
                        UPDATE outbox
                        SET status = 'completed', processed_at = now()
                        WHERE id = %s
                    """, (event_id,))
                else:
                    raise Exception("Delivery returned False")

            except Exception as e:
                new_retry_count = retry_count + 1
                if new_retry_count >= MAX_RETRIES:
                    # Move to dead letter
                    cur.execute("""
                        UPDATE outbox
                        SET status = 'dead_letter',
                            retry_count = %s,
                            last_error = %s,
                            next_retry_at = now() + interval '1 day'
                        WHERE id = %s
                    """, (new_retry_count, str(e), event_id))
                    logger.error(f"Outbox event {event_id} moved to dead_letter after {MAX_RETRIES} retries: {e}")
                else:
                    # Schedule retry with exponential backoff
                    delay_seconds = BASE_RETRY_DELAY * (2 ** retry_count)
                    cur.execute("""
                        UPDATE outbox
                        SET status = 'pending',
                            retry_count = %s,
                            last_error = %s,
                            next_retry_at = now() + interval '%s seconds'
                        WHERE id = %s
                    """, (new_retry_count, str(e), delay_seconds, event_id))
                    logger.warning(f"Outbox event {event_id} retry {new_retry_count}/{MAX_RETRIES} scheduled in {delay_seconds}s: {e}")

            processed += 1

        conn.commit()
        cur.close()
        return processed
    except Exception as e:
        conn.rollback()
        raise
    finally:
        release(conn)


def retry_dead_letter(outbox_id: str, tenant_id: str) -> bool:
    """Manually retry a dead-letter event by resetting to pending."""
    from backend.database import get_conn, release_conn

    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            UPDATE outbox
            SET status = 'pending',
                retry_count = 0,
                last_error = NULL,
                next_retry_at = now()
            WHERE id = %s AND tenant_id = %s::uuid AND status = 'dead_letter'
        """, (outbox_id, tenant_id))
        conn.commit()
        success = cur.rowcount > 0
        cur.close()
        return success
    finally:
        release(conn)