#!/usr/bin/env bash
# scripts/db/restore.sh — restore a RiskUW database backup (safety-guarded).
#
# Usage:
#   DATABASE_URL=postgresql://... CONFIRM=1 ./scripts/db/restore.sh backups/riskuw_....sql.gz
#   ./scripts/db/restore.sh --yes --truncate backups/riskuw_....sql.gz
#
# Safety guards:
#   * Refuses to run without explicit confirmation (CONFIRM=1 or --yes).
#   * Verifies gzip integrity BEFORE touching the database.
#   * Checks the target DB is reachable (pg_isready).
#   * Loads in one transaction with ON_ERROR_STOP=1 — a failed restore
#     rolls back cleanly and never looks successful.
#   * --truncate drops and recreates the public schema first, so a import
#     over an existing (but quiescent) database is a true restore.
#
# NOTE: stop the fastapi/worker containers before restoring so no writers
# are active. For full disaster recovery, point DATABASE_URL at a freshly
# created database rather than at the production one.
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

LOG_DIR="${LOG_DIR:-/var/log/riskuw}"
LOG_FILE="${LOG_DIR}/restore.log"
mkdir -p "$LOG_DIR"

log() { local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"; echo "$msg" | tee -a "$LOG_FILE"; }
die() { log "ERROR: $*"; exit 1; }

# ── Parse args ───────────────────────────────────────────────────────────────
CONFIRM=0
TRUNCATE=0
FILE=""
for arg in "$@"; do
  case "$arg" in
    --yes|-y)           CONFIRM=1 ;;
    --truncate)         TRUNCATE=1 ;;
    --help|-h)
      grep '^#' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) FILE="$arg" ;;
  esac
done

[[ -z "$FILE" ]] && die "Usage: $0 [--yes] [--truncate] <backup.sql.gz>"
[[ -f "$FILE" ]] || die "Backup file not found: $FILE"

case "$FILE" in
  *.sql.gz) GZ=1; gzip -t "$FILE" 2>/dev/null || die "Integrity check FAILED — $FILE is corrupt or truncated" ;;
  *.sql)    GZ=0 ;;
  *)        die "Unsupported backup extension: $FILE (expected .sql.gz or .sql)" ;;
esac

[[ -z "${DATABASE_URL:-}" ]] && die "DATABASE_URL is not set."

# Mask password in any echoed DSN.
dsn_display() { sed -E 's#(://[^:]+:)[^@/]+(@)#\1***\2#' <<<"$1"; }
log "Target: $(dsn_display "$DATABASE_URL")"
log "Backup: $FILE  [$([[ $GZ -eq 1 ]] && echo gzip || echo plain-sql)]"

# ── Reachability check ───────────────────────────────────────────────────────
pg_isready "$DATABASE_URL" >/dev/null 2>&1 \
  || die "Target database is not reachable."

# ── Confirmation gate ────────────────────────────────────────────────────────
if [ "$CONFIRM" -ne 1 ]; then
  [[ -t 0 ]] || die "Refusing to restore non-interactively without confirmation. Pass CONFIRM=1 (env) or --yes."
  read -r -p "This REPLACES data in the target database. Type 'yes' to continue: " ans
  [[ "$ans" == "yes" ]] || die "Aborted (confirmation was not 'yes')."
fi

# ── Optional schema reset (re-import over an existing DB) ────────────────────
if [ "$TRUNCATE" -eq 1 ]; then
  log "Dropping and recreating the public schema..."
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
fi

# ── Restore ──────────────────────────────────────────────────────────────────
START=$(date +%s)
log "Restoring … (single transaction, may take a while)"

if [ "$GZ" -eq 1 ]; then
  zcat "$FILE" | psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -1
else
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -1 -f "$FILE"
fi

END=$(date +%s)
log "Restore complete in $(( END - START ))s. Verify row counts and run the smoke test."