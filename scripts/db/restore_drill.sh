#!/usr/bin/env bash
# scripts/db/restore_drill.sh — CI restore drill: backup → restore to throwaway DB → verify → drop
# Usage:
#   SOURCE_DB_URL=postgresql://... TARGET_DB_URL=postgresql://... ./scripts/db/restore_drill.sh
#   BACKUP_FILE=/path/to/backup.sql.gz ./scripts/db/restore_drill.sh  # restore existing backup
#
# Exit codes:
#   0 = success, 1 = backup failed, 2 = restore failed, 3 = verification failed, 4 = config error

set -euo pipefail

# ── Configuration ──────────────────────────────────────────────────────────────
SOURCE_DB_URL="${SOURCE_DB_URL:-}"
TARGET_DB_URL="${TARGET_DB_URL:-}"
BACKUP_FILE="${BACKUP_FILE:-}"           # if set, skip backup and use this file
BACKUP_DIR="${BACKUP_DIR:-/opt/riskuw/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-1}"
LOG_DIR="${LOG_DIR:-/tmp/riskuw_logs}"
LOG_FILE="${LOG_DIR}/restore_drill.log"
VERIFY_TABLES="${VERIFY_TABLES:-products,uw_user,batch_jobs,audit_event,case_assignments}"
S3_BUCKET="${S3_BUCKET:-}"               # if set, also test S3 download
ALERT_WEBHOOK_URL="${ALERT_WEBHOOK_URL:-}"

mkdir -p "$BACKUP_DIR" "$LOG_DIR"

log() {
  local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
  echo "$msg" | tee -a "$LOG_FILE"
}

log_error() { log "ERROR: $*"; }
log_warn()  { log "WARN:  $*"; }

notify() {
  local title="$1" msg="$2"
  [[ -n "$ALERT_WEBHOOK_URL" ]] || return 0
  local payload
  payload="$(python3 -c 'import json,sys;print(json.dumps({"title":sys.argv[1],"message":sys.argv[2]}))' "$title" "$msg")" \
    || payload="{\"title\":\"$title\",\"message\":\"$msg\"}"
  if command -v curl &>/dev/null; then
    curl -fsS -X POST -H 'Content-Type: application/json' -d "$payload" "$ALERT_WEBHOOK_URL" >/dev/null 2>&1 \
      || log_warn "Webhook notification failed"
  else
    log_warn "curl not installed — skipping notify"
  fi
}

cleanup() {
  local exit_code=$?
  if [[ $exit_code -ne 0 ]]; then
    log_error "Restore drill failed (exit code $exit_code)"
    notify "RiskUW restore drill FAILED" "exit=$exit_code"
  else
    log "Restore drill completed successfully"
    notify "RiskUW restore drill OK" "all checks passed"
  fi
  return $exit_code
}
trap cleanup EXIT

# ── Helpers ────────────────────────────────────────────────────────────────────
run_sql() {
  local db_url="$1" sql="$2"
  local db=$(echo "$db_url" | sed -E 's/.*\/([^?]+).*/\1/')
  local user=$(echo "$db_url" | sed -E 's/.*:\/\/([^:]+):.*/\1/')
  local pass=$(echo "$db_url" | sed -E 's/.*:\/\/[^:]+:([^@]+)@.*/\1/')
  docker exec -e PGPASSWORD="$pass" riskuw_postgres psql -h postgres -p 5432 -U "$user" -d "$db" -v ON_ERROR_STOP=1 -c "$sql" >/dev/null
}

count_rows() {
  local db_url="$1" table="$2"
  local db=$(echo "$db_url" | sed -E 's/.*\/([^?]+).*/\1/')
  local user=$(echo "$db_url" | sed -E 's/.*:\/\/([^:]+):.*/\1/')
  local pass=$(echo "$db_url" | sed -E 's/.*:\/\/[^:]+:([^@]+)@.*/\1/')
  docker exec -e PGPASSWORD="$pass" riskuw_postgres psql -h postgres -p 5432 -U "$user" -d "$db" -tAc "SELECT COUNT(*) FROM $table" 2>/dev/null || echo "0"
}

# ── Validate ───────────────────────────────────────────────────────────────────
if [[ -z "$SOURCE_DB_URL" && -z "$BACKUP_FILE" ]]; then
  log_error "Either SOURCE_DB_URL or BACKUP_FILE must be set"
  exit 4
fi
if [[ -z "$TARGET_DB_URL" ]]; then
  log_error "TARGET_DB_URL must be set"
  exit 4
fi

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
FNAME="restore_drill_${TIMESTAMP}.sql.gz"
FPATH="${BACKUP_DIR}/${FNAME}"

# ── Step 1: Create backup (or use existing) ────────────────────────────────────
if [[ -n "$BACKUP_FILE" ]]; then
  if [[ ! -f "$BACKUP_FILE" ]]; then
    log_error "BACKUP_FILE not found: $BACKUP_FILE"
    exit 1
  fi
  log "Using existing backup: $BACKUP_FILE"
  FPATH="$BACKUP_FILE"
else
  log "Creating backup from $SOURCE_DB_URL → $FNAME"
  START_EPOCH=$(date +%s)
  # Use pg_dump from postgres container to avoid version mismatch
  # Inside docker network, use container name 'postgres' and port 5432
  SOURCE_DB=$(echo "$SOURCE_DB_URL" | sed -E 's/.*\/([^?]+).*/\1/')
  SOURCE_USER=$(echo "$SOURCE_DB_URL" | sed -E 's/.*:\/\/([^:]+):.*/\1/')
  SOURCE_PASS=$(echo "$SOURCE_DB_URL" | sed -E 's/.*:\/\/[^:]+:([^@]+)@.*/\1/')
  docker exec -e PGPASSWORD="$SOURCE_PASS" \
    riskuw_postgres pg_dump -h postgres -p 5432 -U "$SOURCE_USER" -d "$SOURCE_DB" | gzip > "$FPATH"
  END_EPOCH=$(date +%s)
  DURATION=$(( END_EPOCH - START_EPOCH ))

  if ! gzip -t "$FPATH" 2>/dev/null; then
    log_error "Backup integrity check failed"
    rm -f "$FPATH"
    exit 1
  fi
  FILE_SIZE=$(du -sh "$FPATH" | cut -f1)
  log "Backup complete: $FNAME  size=$FILE_SIZE  duration=${DURATION}s"
fi

# ── Step 2: Create throwaway target database ───────────────────────────────────
TARGET_DB_NAME="${TARGET_DB_URL##*/}"
TARGET_DB_HOST_PORT="${TARGET_DB_URL%/*}"
TARGET_DB_HOST_PORT="${TARGET_DB_HOST_PORT#*@}"
TARGET_DB_USER="${TARGET_DB_URL#*://}"
TARGET_DB_USER="${TARGET_DB_USER%%:*}"

log "Preparing target database: $TARGET_DB_NAME on $TARGET_DB_HOST_PORT"

# Terminate existing connections and drop/recreate (use full URL with password)
ADMIN_DB_URL="${TARGET_DB_URL/$TARGET_DB_NAME/postgres}"
run_sql "$ADMIN_DB_URL" \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$TARGET_DB_NAME' AND pid <> pg_backend_pid();" 2>/dev/null || true
run_sql "$ADMIN_DB_URL" \
  "DROP DATABASE IF EXISTS $TARGET_DB_NAME;"
run_sql "$ADMIN_DB_URL" \
  "CREATE DATABASE $TARGET_DB_NAME;"

log "Target database recreated"

# ── Step 3: Restore backup ─────────────────────────────────────────────────────
log "Restoring $FPATH → $TARGET_DB_URL"
START_EPOCH=$(date +%s)
TARGET_DB=$(echo "$TARGET_DB_URL" | sed -E 's/.*\/([^?]+).*/\1/')
TARGET_USER=$(echo "$TARGET_DB_URL" | sed -E 's/.*:\/\/([^:]+):.*/\1/')
TARGET_PASS=$(echo "$TARGET_DB_URL" | sed -E 's/.*:\/\/[^:]+:([^@]+)@.*/\1/')
gunzip -c "$FPATH" | docker exec -i -e PGPASSWORD="$TARGET_PASS" \
  riskuw_postgres psql -h postgres -p 5432 -U "$TARGET_USER" -d "$TARGET_DB" -v ON_ERROR_STOP=1 -q >/dev/null
END_EPOCH=$(date +%s)
DURATION=$(( END_EPOCH - START_EPOCH ))
log "Restore complete: duration=${DURATION}s"

# ── Step 4: Verify data integrity ──────────────────────────────────────────────
log "Verifying restored data..."
IFS=',' read -ra TABLES <<< "$VERIFY_TABLES"
TOTAL_ROWS=0
for table in "${TABLES[@]}"; do
  table=$(echo "$table" | xargs)  # trim
  count=$(count_rows "$TARGET_DB_URL" "$table")
  if [[ "$count" -eq 0 ]]; then
    log_warn "Table $table has 0 rows (may be expected for empty tables)"
  else
    log "  $table: $count rows"
  fi
  TOTAL_ROWS=$((TOTAL_ROWS + count))
done

if [[ "$TOTAL_ROWS" -eq 0 ]]; then
  log_error "Verification failed: all tables have 0 rows"
  exit 3
fi

log "Verification passed: $TOTAL_ROWS total rows across ${#TABLES[@]} tables"

# ── Step 5: Test S3 download (optional) ────────────────────────────────────────
if [[ -n "$S3_BUCKET" ]]; then
  log "Testing S3 download from s3://$S3_BUCKET/backups/"
  S3_FPATH="${BACKUP_DIR}/s3_test_${TIMESTAMP}.sql.gz"
  if command -v aws &>/dev/null; then
    aws s3 cp "s3://${S3_BUCKET}/backups/${FNAME}" "$S3_FPATH" --quiet
  elif command -v rclone &>/dev/null; then
    rclone copy "${S3_BUCKET}:backups/${FNAME}" "$S3_FPATH"
  else
    log_warn "S3_BUCKET set but no aws/rclone CLI — skipping S3 test"
  fi
  if [[ -f "$S3_FPATH" ]] && gzip -t "$S3_FPATH" 2>/dev/null; then
    log "S3 download integrity check passed"
    rm -f "$S3_FPATH"
  else
    log_error "S3 download failed or corrupt"
    exit 2
  fi
fi

# ── Step 6: Prune old drill backups ────────────────────────────────────────────
PRUNED=$(find "$BACKUP_DIR" -name "restore_drill_*.sql.gz" -mtime +"$RETENTION_DAYS" -print -delete | wc -l)
if [[ "$PRUNED" -gt 0 ]]; then
  log "Pruned $PRUNED old drill backup(s)"
fi

log "Restore drill completed successfully"
exit 0