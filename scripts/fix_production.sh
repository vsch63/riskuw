#!/bin/bash
# Fix production deployment script for riskuw.online
# Run as root on the remote server
# WARNING: Uses credentials from .env file - ensure .env exists with correct values

set -e

APP_DIR="/opt/riskuw"
LOG_FILE="/var/log/riskuw/deploy.log"

echo "=========================================="
echo "$(date) - Production Fix Script Started"
echo "==========================================" | tee -a "$LOG_FILE"

# Check if .env exists
if [ ! -f "$APP_DIR/.env" ]; then
  echo "ERROR: $APP_DIR/.env not found!" | tee -a "$LOG_FILE"
  exit 1
fi

# Source environment variables
set -a
source "$APP_DIR/.env"
set +a

# 1. Kill zombie nginx processes
echo "[1/7] Cleaning up zombie nginx processes..." | tee -a "$LOG_FILE"
pkill -9 nginx 2>/dev/null || true
sleep 2

# 2. Stop all docker containers (clean slate)
echo "[2/7] Stopping existing containers..." | tee -a "$LOG_FILE"
cd "$APP_DIR"
docker compose down 2>/dev/null || true
sleep 5

# 3. Create docker-compose without vault (it was causing startup failures)
echo "[3/7] Creating docker-compose override without vault..." | tee -a "$LOG_FILE"
cat > "$APP_DIR/docker-compose.no-vault.yml" << 'COMPOSE'
version: '3.8'
services:
  postgres:
    image: pgvector/pgvector:pg16
    container_name: riskuw_postgres
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${DB_USER:-uw_user}
      POSTGRES_PASSWORD: ${DB_PASSWORD}
      POSTGRES_DB: ${DB_NAME:-uw_platform}
    ports:
      - "5433:5432"
    volumes:
      - riskuw_postgres_data:/var/lib/postgresql/data
      - ./migrations:/docker-entrypoint-initdb.d:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${DB_USER:-uw_user} -d ${DB_NAME:-uw_platform}"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 20s
    networks:
      - riskuw-network

  redis:
    image: redis:7-alpine
    container_name: riskuw_redis
    restart: unless-stopped
    command: >
      redis-server
      --maxmemory 256mb
      --maxmemory-policy allkeys-lru
      --appendonly yes
    ports:
      - "6380:6379"
    volumes:
      - riskuw_redis_data:/data
    healthcheck:
      test: ["CMD-SHELL", "redis-cli ping"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - riskuw-network

  fastapi:
    build:
      context: .
      dockerfile: Dockerfile.backend
    image: vsch63/riskuw-backend:latest
    container_name: riskuw_fastapi
    restart: unless-stopped
    env_file: .env
    environment:
      VAULT_ENABLED: "false"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    ports:
      - "8001:8000"
    volumes:
      - riskuw_fastapi_logs:/app/logs
    healthcheck:
      test: ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 30s
    networks:
      - riskuw-network
      - dnb_default

  worker:
    build:
      context: .
      dockerfile: Dockerfile.backend
    image: vsch63/riskuw-backend:latest
    container_name: riskuw_worker
    restart: unless-stopped
    command: python3 -m services.job_queue
    dns:
      - 8.8.8.8
      - 8.8.4.4
    env_file: .env
    environment:
      VAULT_ENABLED: "false"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    volumes:
      - riskuw_worker_logs:/app/logs
    networks:
      - riskuw-network

  frontend:
    build:
      context: .
      dockerfile: Dockerfile.frontend
      args:
        VITE_API_BASE: ""
    image: riskuw-frontend
    container_name: riskuw_frontend
    restart: unless-stopped
    depends_on:
      fastapi:
        condition: service_healthy
    ports:
      - "3002:80"
    networks:
      - riskuw-network

volumes:
  riskuw_postgres_data:
    name: riskuw_postgres_data
  riskuw_redis_data:
    name: riskuw_redis_data
  riskuw_fastapi_logs:
    name: riskuw_fastapi_logs
  riskuw_worker_logs:
    name: riskuw_worker_logs

networks:
  riskuw-network:
    name: riskuw-network
    driver: bridge
  dnb_default:
    external: true
COMPOSE

echo "[4/7] Pulling latest code..." | tee -a "$LOG_FILE"
git fetch --all --tags
git reset --hard origin/main
echo "   → Now at $(git rev-parse --short HEAD)" | tee -a "$LOG_FILE"

# 5. Start services
echo "[5/7] Starting services..." | tee -a "$LOG_FILE"
docker compose -f docker-compose.yml -f docker-compose.no-vault.yml up -d postgres redis fastapi worker frontend

# 6. Wait for services to be healthy
echo "[6/7] Waiting for services..." | tee -a "$LOG_FILE"
for i in {1..60}; do
  if curl -s http://localhost:8001/health | grep -q "ok"; then
    echo "   → Backend is healthy!" | tee -a "$LOG_FILE"
    break
  fi
  if [ $i -eq 60 ]; then
    echo "   → Backend health check timed out" | tee -a "$LOG_FILE"
    docker compose -f docker-compose.yml -f docker-compose.no-vault.yml logs fastapi | tail -20 | tee -a "$LOG_FILE"
  fi
  sleep 1
done

# 7. Verify frontend
echo "[7/7] Verifying frontend..." | tee -a "$LOG_FILE"
sleep 2
if curl -s http://localhost:3002 | grep -q "RiskUW"; then
  echo "   → Frontend is serving React app!" | tee -a "$LOG_FILE"
else
  echo "   → Frontend check: $(curl -s http://localhost:3002 | head -c 200)" | tee -a "$LOG_FILE"
fi

echo "=========================================="
echo "$(date) - Production Fix Complete"
echo "==========================================" | tee -a "$LOG_FILE"
echo ""
echo "Services running:"
docker compose -f docker-compose.yml -f docker-compose.no-vault.yml ps 2>&1 | head -20
echo ""
echo "Test URLs:"
echo "  http://localhost:3002  (frontend)"
echo "  http://localhost:8001/health  (backend health)"
echo "  https://riskuw.online  (production site)"