#!/usr/bin/env bash
# deploy.sh — Deploy RiskUW to 156.67.103.73
# Usage: ./deploy.sh [user@host] [--dry-run]

set -euo pipefail

# ── Config ──────────────────────────────────────────────────────────────
REMOTE_HOST="root@156.67.103.73"
DRY_RUN=false

# Parse args
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    *@*) REMOTE_HOST="$arg" ;;
  esac
done

LOCAL_PROJECT="/opt/riskuw"
REMOTE_PROJECT="/opt/riskuw"
ENV_FILE=".env.production"

# Colors
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
log()  { echo -e "${BLUE}[$(date '+%H:%M:%S')]${NC} $*"; }
ok()   { echo -e "${GREEN}✓${NC} $*"; }
warn() { echo -e "${YELLOW}⚠${NC} $*"; }
err()  { echo -e "${RED}✗${NC} $*"; }

# ── Pre-flight checks ───────────────────────────────────────────────────
log "Pre-flight checks..."

# Check local files exist
for f in docker-compose.yml Dockerfile.backend docker/nginx-frontend.conf backend/main.py frontend/package.json; do
  [[ -f "$LOCAL_PROJECT/$f" ]] || { err "Missing $f"; exit 1; }
done
ok "Local project files present"

# Check SSH connectivity (skip in dry-run)
if ! $DRY_RUN; then
  log "Testing SSH to $REMOTE_HOST..."
  ssh -o ConnectTimeout=10 "$REMOTE_HOST" "echo 'SSH ok'" || { err "SSH failed"; exit 1; }
  ok "SSH connection works"
else
  log "Skipping SSH test (dry-run)"
fi

# Check .env.production exists locally
if [[ ! -f "$LOCAL_PROJECT/$ENV_FILE" ]]; then
  warn "$ENV_FILE not found locally. Checking for .env.production-156..."
  if [[ -f "$LOCAL_PROJECT/.env.production-156" ]]; then
    cp "$LOCAL_PROJECT/.env.production-156" "$LOCAL_PROJECT/$ENV_FILE"
    ok "Copied .env.production-156 → .env.production"
  else
    err "$ENV_FILE missing! Create it with real secrets (SMTP_PASSWORD, ANTHROPIC_API_KEY, DB_PASSWORD, etc.)"
    exit 1
  fi
fi
ok "Environment file ready"

# ── Sync files ──────────────────────────────────────────────────────────
log "Syncing project to $REMOTE_HOST:$REMOTE_PROJECT..."

RSYNC_EXCLUDES=(
  --exclude '.git'
  --exclude 'node_modules'
  --exclude '__pycache__'
  --exclude '*.pyc'
  --exclude '.pytest_cache'
  --exclude '*.log'
  --exclude '*.pid'
  --exclude 'riskuw_postgres_data'
  --exclude 'riskuw_redis_data'
  --exclude 'riskuw_vault_data'
  --exclude 'riskuw_ollama_data'
  --exclude 'riskuw_prometheus_data'
  --exclude 'riskuw_loki_data'
  --exclude 'riskuw_tempo_data'
  --exclude 'riskuw_grafana_data'
  --exclude '.env*'
  --exclude '*.md'
  --exclude 'DEPLOYMENT_GUIDE*'
  --exclude 'test_*'
)

if $DRY_RUN; then
  log "Dry-run: would run rsync with excludes:"
  printf '  %s\n' "${RSYNC_EXCLUDES[@]}"
else
  rsync -avz "${RSYNC_EXCLUDES[@]}" "$LOCAL_PROJECT/" "$REMOTE_HOST:$REMOTE_PROJECT/"
  ok "Files synced"
fi

# ── Remote deploy ───────────────────────────────────────────────────────
if $DRY_RUN; then
  log "Dry run complete. Run without --dry-run to actually deploy."
  exit 0
fi

log "Deploying on remote host..."

ssh "$REMOTE_HOST" << 'REMOTE_EOF'
set -euo pipefail
cd /opt/riskuw

# Ensure .env.production exists on remote
if [[ ! -f .env.production ]]; then
  echo "ERROR: .env.production missing on remote!" >&2
  exit 1
fi

# Load env for docker compose
set -a
source .env.production
set +a

# Stop existing stack gracefully
echo "Stopping existing containers..."
docker compose down --remove-orphans || true

# Pull base images (optional, speeds up build)
docker compose pull --ignore-pull-failures 2>/dev/null || true

# Build and start
echo "Building and starting services..."
docker compose up -d --build

# Wait for services to be healthy
echo "Waiting for services to stabilize..."
sleep 10

# Health checks
echo "Running health checks..."
for i in {1..30}; do
  if curl -sf http://localhost:8001/health | grep -q '"status":"ok"'; then
    echo "✓ FastAPI healthy"
    break
  fi
  sleep 2
  [[ $i -eq 30 ]] && { echo "✗ FastAPI health check failed"; docker compose logs --tail=20 fastapi; exit 1; }
done

if curl -sf http://localhost:3002 | grep -q '<html'; then
  echo "✓ Frontend serving"
else
  echo "✗ Frontend check failed"; docker compose logs --tail=20 frontend; exit 1
fi

# Show status
docker compose ps
echo ""
echo "=== Deployment successful ==="
echo "API:  http://localhost:8001"
echo "UI:   http://localhost:3002"
echo "Docs: http://localhost:8001/docs"
REMOTE_EOF

ok "Remote deployment complete"

# ── Post-deploy info ────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  RiskUW deployed to $REMOTE_HOST${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo "Access via SSH tunnel:"
echo "  ssh -L 3002:localhost:3002 -L 8001:localhost:8001 $REMOTE_HOST"
echo "  Then open: http://localhost:3002"
echo ""
echo "Or configure nginx/SSL on the server for public domain access."
echo ""
echo "Useful commands on server:"
echo "  ssh $REMOTE_HOST 'cd /opt/riskuw && docker compose logs -f fastapi'"
echo "  ssh $REMOTE_HOST 'cd /opt/riskuw && docker compose ps'"
echo "  ssh $REMOTE_HOST 'cd /opt/riskuw && docker compose restart fastapi frontend'"