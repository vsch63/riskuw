#!/usr/bin/env python3
"""
verify_audit_chain.py — verify the audit_trail tamper-evident chain (V051).

Runs the SQL integrity checks (that is, it recomputes hashes with the same
Postgres function the trigger used — no cross-language drift) and reports:

  1. Rows with a row_hash that no longer matches the canonical hash (tamper).
  2. Chain links that don't match their predecessor's row_hash.

Exit code 1 on any breach so CI / cron can alert.

Usage:
    DATABASE_URL=postgresql://... python3 scripts/admin/verify_audit_chain.py
"""
from __future__ import annotations

import os
import sys

import psycopg2

DB_URL = os.environ.get("DATABASE_URL", "")

INTEGRITY_SQL = """
SELECT
    COUNT(*)                                                          AS total,
    COUNT(*) FILTER (WHERE row_hash = public.riskuw_audit_hash(COALESCE(prev_hash,''), audit_trail))  AS valid
FROM public.audit_trail;
"""

BROKEN_LINKS_SQL = """
WITH chained AS (
    SELECT id, prev_hash, lag(row_hash) OVER (ORDER BY id) AS expect
    FROM public.audit_trail
)
SELECT COUNT(*) AS broken_links
FROM chained
WHERE chained.prev_hash IS DISTINCT FROM COALESCE(chained.expect, '');
"""

MISMATCH_SQL = """
SELECT id, event_id, occurred_at,
       left(COALESCE(prev_hash,''), 12) AS prev_prefix,
       left(row_hash, 12)               AS stored_prefix,
       left(public.riskuw_audit_hash(COALESCE(prev_hash,''), audit_trail), 12) AS computed_prefix
FROM public.audit_trail
WHERE row_hash IS DISTINCT FROM public.riskuw_audit_hash(COALESCE(prev_hash,''), audit_trail)
ORDER BY id
LIMIT 20;
"""


def main() -> int:
    if not DB_URL:
        print("ERROR: DATABASE_URL is not set.", file=sys.stderr)
        return 2

    try:
        conn = psycopg2.connect(DB_URL)
        cur = conn.cursor()
    except psycopg2.Error as exc:
        print(f"ERROR: cannot connect: {exc}", file=sys.stderr)
        return 2

    try:
        cur.execute(INTEGRITY_SQL)
        total, valid = cur.fetchone()

        cur.execute(BROKEN_LINKS_SQL)
        broken_links = cur.fetchone()[0]

        print(f"audit_trail chain: {valid}/{total} rows valid, {broken_links} broken links")

        if valid != total or broken_links:
            print("  BREACH DETECTED — first mismatches:", flush=True)
            cur.execute(MISMATCH_SQL)
            for row in cur.fetchall():
                print(
                    f"  id={row[0]} event={row[1]} at={row[2]} "
                    f"stored={row[4]} expected={row[5]}"
                )
            return 1

        print("  PASS — audit log is intact.")
        return 0
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())