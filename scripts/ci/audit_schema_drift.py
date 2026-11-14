"""
scripts/ci/audit_schema_drift.py
─────────────────────────────────
Schema drift audit: compares the canonical schema (what `make ci-test`
produces from migrations on a fresh `riskuw_ci` DB) against the dev `riskuw`
DB. Reports:
  1. Tables present in dev but missing from migrations (hand-applied drift)
  2. Columns present in dev but missing from migrations
  3. Backend INSERT/UPDATE column references that don't exist in canonical schema

Exit code 0 = no drift; 1 = drift found.
"""
from __future__ import annotations

import os
import re
import sys

import psycopg2
import psycopg2.extras

# ── DB connections ──────────────────────────────────────────────────────────────
# Both databases are on the same container (riskuw_postgres) mapped to port 5433
DEV_DB_URL = os.environ.get("DEV_DATABASE_URL", "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw")
CI_DB_URL = os.environ.get("CI_DATABASE_URL", "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw_ci")

BACKEND_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "backend")

# Known drift — columns that exist on the dev DB (hand-applied) but are NOT in
# any migration and NOT referenced by active backend code. Documented for
# awareness; they don't break fresh-DB deploys because no code path uses them.
# Remove from this list once a migration adds them (or they're dropped from dev).
KNOWN_DRIFT_COLUMNS = {
    "proposal_benefit.ai_recommendation",  # dev-only, no code reference
    "proposal_benefit.flat_extra",          # dev-only, no code reference in persistence path
}

# Known drift — tables present on dev but not in migrations (dead/hand-applied).
KNOWN_DRIFT_TABLES = set()


def get_schema(conn_url: str) -> dict:
    """Return {table: {column: type}} for all tables in public schema."""
    conn = psycopg2.connect(conn_url, cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position
        """)
        schema: dict[str, dict] = {}
        for row in cur.fetchall():
            t = row["table_name"]
            schema.setdefault(t, {})[row["column_name"]] = row["data_type"]
        return schema
    finally:
        conn.close()


def get_backend_table_column_refs() -> dict:
    """Scan backend Python for INSERT/UPDATE column references per table."""
    refs: dict[str, set] = {}
    pattern = re.compile(
        r"(?:INSERT\s+INTO|UPDATE)\s+(\w+)\b.*?"
        r"(?:\(([\w,\s]+)\)|SET\s+([\w,\s=]+))",
        re.IGNORECASE | re.DOTALL,
    )
    col_in_values = re.compile(r"INSERT\s+INTO\s+\w+\s*\(([^)]+)\)", re.IGNORECASE)
    col_in_set = re.compile(r"UPDATE\s+\w+\s+SET\s+([^;]+?)(?:WHERE|RETURNING|$)", re.IGNORECASE | re.DOTALL)

    for root, _dirs, files in os.walk(BACKEND_DIR):
        # Skip dead backup files
        if "back" in root.lower() or root.endswith(".back") or root.endswith(".bak"):
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            if "back" in f.lower() or f.endswith(".bak"):
                continue
            path = os.path.join(root, f)
            try:
                with open(path, "r") as fh:
                    content = fh.read()
            except Exception:
                continue

            for m in col_in_values.finditer(content):
                cols = [c.strip() for c in m.group(1).split(",")]
                table = re.search(r"INSERT\s+INTO\s+(\w+)", content[:m.start() + 200], re.IGNORECASE)
                if table:
                    refs.setdefault(table.group(1), set()).update(cols)

            for m in col_in_set.finditer(content):
                cols = re.findall(r"(\w+)\s*=", m.group(1))
                table = re.search(r"UPDATE\s+(\w+)", content[:m.start() + 200], re.IGNORECASE)
                if table:
                    refs.setdefault(table.group(1), set()).update(cols)

    return refs


def main() -> int:
    print("=" * 70)
    print("SCHEMA DRIFT AUDIT")
    print("=" * 70)

    try:
        ci_schema = get_schema(CI_DB_URL)
    except Exception as e:
        print(f"ERROR: cannot connect to CI DB ({CI_DB_URL}): {e}")
        return 2
    try:
        dev_schema = get_schema(DEV_DB_URL)
    except Exception as e:
        print(f"ERROR: cannot connect to DEV DB ({DEV_DB_URL}): {e}")
        return 2

    findings = []

    # 1. Tables in dev but missing from CI (hand-applied drift)
    dev_only_tables = set(dev_schema) - set(ci_schema)
    if dev_only_tables:
        print("\n[1] TABLES in dev but NOT in migrations (hand-applied drift):")
        for t in sorted(dev_only_tables):
            if t in KNOWN_DRIFT_TABLES:
                print(f"    - {t}  (documented known drift)")
            else:
                print(f"    - {t}")
                findings.append(f"table:{t}")

    # 2. Columns in dev but missing from CI
    print("\n[2] COLUMNS in dev but NOT in migrations:")
    col_drift = False
    documented_drift = []
    for t in sorted(set(dev_schema) & set(ci_schema)):
        dev_cols = dev_schema[t]
        ci_cols = ci_schema[t]
        missing = set(dev_cols) - set(ci_cols)
        if missing:
            # Filter out known documented drift
            real_missing = [c for c in missing if f"{t}.{c}" not in KNOWN_DRIFT_COLUMNS]
            documented = [c for c in missing if f"{t}.{c}" in KNOWN_DRIFT_COLUMNS]
            if real_missing:
                col_drift = True
                print(f"    {t}: {', '.join(sorted(real_missing))}")
                for c in real_missing:
                    findings.append(f"col:{t}.{c}")
            if documented:
                for c in documented:
                    documented_drift.append(f"col:{t}.{c}")
                    print(f"    {t}: {c}  (documented known drift)")
    if documented_drift:
        print(f"    (Documented drift: {len(documented_drift)} column(s))")
    if not col_drift:
        print("    (none)")

    # 3. Backend references vs canonical schema
    print("\n[3] BACKEND column refs not in canonical (CI) schema:")
    refs = get_backend_table_column_refs()
    ref_drift = False
    # Tables that don't exist in CI at all
    skip_tables = {"information_schema", "pg_catalog"}
    for table, cols in sorted(refs.items()):
        if table in skip_tables:
            continue
        if table not in ci_schema:
            # Table might be a known alias or CTE; report only if it looks like a real table
            if table.endswith("_view") or table in dev_schema:
                print(f"    {table}: (table not in CI schema)")
                findings.append(f"reftable:{table}")
                ref_drift = True
            continue
        ci_cols = set(ci_schema[table])
        missing = {c for c in cols if c not in ci_cols}
        if missing:
            ref_drift = True
            print(f"    {table}: {', '.join(sorted(missing))}")
            for c in missing:
                findings.append(f"refcol:{table}.{c}")
    if not ref_drift:
        print("    (none)")

    print("\n" + "=" * 70)
    if findings:
        print(f"DRIFT FOUND: {len(findings)} finding(s)")
        print("=" * 70)
        return 1
    else:
        print("CLEAN: 0 drift findings")
        print("=" * 70)
        return 0


if __name__ == "__main__":
    sys.exit(main())
