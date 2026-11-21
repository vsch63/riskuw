#!/usr/bin/env python3
"""
backend/scripts/publish_outbox.py
─────────────────────────────────
Background worker to publish outbox events.
Run as a cron job or long-running daemon.
"""
import sys
import os
import time
import logging

sys.path.insert(0, '/opt/riskuw')

os.environ["ENVIRONMENT"] = "production"
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_URL", "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw")
os.environ["JWT_SECRET"] = os.environ.get("JWT_SECRET", "change-me")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from backend.services.outbox import publish_outbox_events


def run_daemon(poll_interval: int = 30, batch_size: int = 100):
    """Run as long-running daemon."""
    logger.info(f"Starting outbox publisher daemon (poll={poll_interval}s, batch={batch_size})")
    while True:
        try:
            processed = publish_outbox_events(max_batch=batch_size)
            if processed > 0:
                logger.info(f"Processed {processed} outbox events")
        except Exception as e:
            logger.error(f"Error processing outbox: {e}")
        time.sleep(poll_interval)


def run_once(batch_size: int = 100) -> int:
    """Run once and exit (for cron)."""
    processed = publish_outbox_events(max_batch=batch_size)
    logger.info(f"Processed {processed} outbox events")
    return processed


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Outbox publisher")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--poll-interval", type=int, default=30, help="Poll interval in seconds (daemon mode)")
    parser.add_argument("--batch-size", type=int, default=100, help="Batch size per iteration")
    args = parser.parse_args()

    if args.daemon:
        run_daemon(poll_interval=args.poll_interval, batch_size=args.batch_size)
    else:
        run_once(batch_size=args.batch_size)