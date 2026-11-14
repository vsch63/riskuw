#!/usr/bin/env bash
# scripts/db/backup.sh — daily DB backup to /opt/riskuw/backups/
# Enhanced with logging, error handling, integrity checks, and optional S3 upload.
#
# Usage:
#   DATABASE_URL=postgresql://... ./scripts/db/backup.sh
#   S3_BUCKET=my-bucket ./scripts/db/backup.sh          # also upload to S3
#   BACKUP_RETENTION_DAYS=30 ./scripts/db/backup.sh      # keep 30 days (default: 14)
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# ── Configuration ──────────────────────────────────────────────────────────────
BACKUP_DIR="${BACKUP_DIR:-/opt/riskuw/backups}"
LOG_DIR="${LOG_DIR:-/var/log/riskuw}"
LOG_FILE="${LOG_DIR}/backup.log"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
S3_BUCKET="${S3_BUCKET:-}"            # set to enable optional S3 upload
ALERT_WEBHOOK_URL="${ALERT_WEBHOOK_URL:-}"  # set to POST a webhook on failure
NOTIFY_ON_SUCCESS="${NOTIFY_ON_SUCCESS:-false}"  # "true" → also notify on success
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
FNAME="riskuw_${TIMESTAMP}.sql.gz"
FPATH="${BACKUP_DIR}/${FNAME}"

# ── Helpers ────────────────────────────────────────────────────────────────────
mkdir -p "$BACKUP_DIR" "$LOG_DIR"

log() {
  local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
  echo "$msg" | tee -a "$LOG_FILE"
}

log_error() {
  log "ERROR: $*"
}

log_warn() {
  log "WARN: $*"
}

# Post a JSON webhook alert (Slack/Teams/Opsgenie style). No-op unless
# ALERT_WEBHOOK_URL is set. Never fails the backup on notify problems.
notify() {
  local title="$1" msg="$2"
  [[ -n "$ALERT_WEBHOOK_URL" ]] || return 0
  local payload
  payload="$(python3 -c 'import json,sys;print(json.dumps({"title":sys.argv[1],"message":sys.argv[2]}))' "$title" "$msg")" \
    || payload="{\"title\":\"$title\",\"message\":\"$msg\"}"
  if command -v curl &>/dev/null; then
    curl -fsS -X POST -H 'Content-Type: application/json' \
      -d "$payload" "$ALERT_WEBHOOK_URL" >/dev/null 2>&1 \
      || log_warn "Webhook notification failed to $ALERT_WEBHOOK_URL"
  else
    log_warn "ALERT_WEBHOOK_URL is set but curl is not installed — skipping notify"
  fi
}

cleanup() {
  local exit_code=$?
  if [[ $exit_code -ne 0 ]]; then
    log_error "Backup failed (exit code $exit_code)"
    notify "RiskUW backup FAILED" "exit=$exit_code file=$FNAME"
    # Remove partial file if it exists
    [[ -f "$FPATH" ]] && rm -f "$FPATH"
  fi
  return $exit_code
}
trap cleanup EXIT

# ── Validate ───────────────────────────────────────────────────────────────────
if [[ -z "${DATABASE_URL:-}" ]]; then
  log_error "DATABASE_URL is not set. Exiting."
  exit 1
fi

# ── Dump ───────────────────────────────────────────────────────────────────────
log "Starting backup → $FNAME"

START_EPOCH=$(date +%s)

pg_dump "$DATABASE_URL" | gzip > "$FPATH"

END_EPOCH=$(date +%s)
DURATION=$(( END_EPOCH - START_EPOCH ))

# ── Integrity check ────────────────────────────────────────────────────────────
if ! gzip -t "$FPATH" 2>/dev/null; then
  log_error "Integrity check failed — gzip file is corrupt: $FPATH"
  rm -f "$FPATH"
  exit 1
fi

FILE_SIZE=$(du -sh "$FPATH" | cut -f1)
log "Backup complete: $FNAME  size=$FILE_SIZE  duration=${DURATION}s"
if [[ "$NOTIFY_ON_SUCCESS" == "true" ]]; then
  notify "RiskUW backup OK" "file=$FNAME size=$FILE_SIZE duration=${DURATION}s"
fi

# ── Optional S3 upload ─────────────────────────────────────────────────────────
if [[ -n "$S3_BUCKET" ]]; then
  if command -v aws &>/dev/null; then
    log "Uploading to s3://${S3_BUCKET}/backups/${FNAME}"
    aws s3 cp "$FPATH" "s3://${S3_BUCKET}/backups/${FNAME}" --quiet
    log "S3 upload complete"
  elif command -v rclone &>/dev/null; then
    log "Uploading to ${S3_BUCKET}:backups/${FNAME}"
    rclone copy "$FPATH" "${S3_BUCKET}:backups/${FNAME}"
    log "rclone upload complete"
  else
    log_error "S3_BUCKET set but neither 'aws' nor 'rclone' CLI found — skipping upload"
  fi
fi

# ── Prune old backups ─────────────────────────────────────────────────────────
PRUNED=$(find "$BACKUP_DIR" -name "*.sql.gz" -mtime +"$RETENTION_DAYS" -print -delete | wc -l)
if [[ "$PRUNED" -gt 0 ]]; then
  log "Pruned $PRUNED backup(s) older than ${RETENTION_DAYS} days"
fi

log "Done. Current backups: $(ls -1 "$BACKUP_DIR"/*.sql.gz 2>/dev/null | wc -l)"
