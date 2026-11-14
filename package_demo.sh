#!/bin/bash
# ============================================================
# package_demo.sh
# Creates a complete demo package for Liberty Insurance
# Run on the development machine to export images + data
# ============================================================

set -euo pipefail

PACKAGE_DIR="riskuw-liberty-demo-$(date +%Y%m%d)"
OUTPUT_DIR="$HOME/$PACKAGE_DIR"

echo "========================================="
echo "RiskUW Demo Package Builder"
echo "Target: $OUTPUT_DIR"
echo "========================================="

mkdir -p "$OUTPUT_DIR"

# -----------------------------------------------------------------------------
# 1. Export Docker Images
# -----------------------------------------------------------------------------
echo ""
echo "[1/5] Exporting Docker images..."

docker save vsch63/riskuw-backend:latest | gzip > "$OUTPUT_DIR/riskuw-backend-latest.tar.gz"
echo "  ✓ Backend image saved"

docker save riskuw-frontend:latest | gzip > "$OUTPUT_DIR/riskuw-frontend-latest.tar.gz"
echo "  ✓ Frontend image saved"

# Also save base images for offline install (pull if needed)
for img in postgres:16-alpine redis:7-alpine hashicorp/vault:1.17 prom/prometheus:v2.54.1 grafana/grafana:11.2.1 nginx:1.27-alpine alpine:3.19; do
    echo "  Pulling $img..."
    docker pull "$img" >/dev/null 2>&1 || true
    safe_name=$(echo "$img" | sed 's|[/:]|-|g')
    docker save "$img" | gzip > "$OUTPUT_DIR/${safe_name}.tar.gz"
    echo "  ✓ Saved $img"
done
echo "  ✓ Base images saved"

# -----------------------------------------------------------------------------
# 2. Export Database with Liberty Tenant Data
# -----------------------------------------------------------------------------
echo ""
echo "[2/5] Exporting database with Liberty tenant..."

# Ensure containers are running
docker compose up -d postgres
sleep 10

# Dump database (use DB_NAME from .env or default to riskuw)
DB_NAME=$(grep '^DB_NAME=' .env | cut -d'=' -f2)
DB_NAME=${DB_NAME:-riskuw}

docker compose exec -T postgres pg_dump -U uw_user -d "$DB_NAME" \
  --no-owner --no-privileges --clean --if-exists \
  | gzip > "$OUTPUT_DIR/riskuw-liberty-db.sql.gz"

echo "  ✓ Database dump saved (database: $DB_NAME)"

# -----------------------------------------------------------------------------
# 3. Copy Configuration Files
# -----------------------------------------------------------------------------
echo ""
echo "[3/5] Copying configuration files..."

cp docker-compose.yml "$OUTPUT_DIR/"
cp .env.example "$OUTPUT_DIR/.env.template" 2>/dev/null || cat > "$OUTPUT_DIR/.env.template" <<'ENVEOF'
# ==========================================
# RiskUW Demo - Liberty Insurance Tenant
# ==========================================
# Copy this file to .env and fill in values

DB_USER=uw_user
DB_PASSWORD=uw_password_change_in_prod
DB_NAME=uw_platform

JWT_SECRET=CHANGE_ME_GENERATE_WITH_python_-c_"import_secrets;_print(secrets.token_hex(32))"

ENVIRONMENT=production
MFA_ENFORCED=false

VAULT_ADDR=http://vault:8200
VAULT_TOKEN=dev-root-token-change-in-prod
VAULT_KV_MOUNT=secret
VAULT_KV_PATH_PREFIX=riskuw

GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=grafana-admin-change-me
GRAFANA_ROOT_URL=http://localhost:3004

OLLAMA_HOST=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:7b-instruct

BACKUP_RETENTION_DAYS=14
ENVEOF

cp -r docker/ "$OUTPUT_DIR/"
cp -r migrations/ "$OUTPUT_DIR/"
cp -r scripts/ "$OUTPUT_DIR/"

# Copy Dockerfiles
cp Dockerfile.backend "$OUTPUT_DIR/"
cp Dockerfile.frontend "$OUTPUT_DIR/"

# Copy installation guide
cp RiskUW_Demo_Installation_Guide.md "$OUTPUT_DIR/"

echo "  ✓ Config files copied"

# -----------------------------------------------------------------------------
# 4. Create Offline Load Script
# -----------------------------------------------------------------------------
echo ""
echo "[4/5] Creating offline load script..."

cat > "$OUTPUT_DIR/load_images.sh" <<'LOADSCRIPT'
#!/bin/bash
# load_images.sh - Load all Docker images from tar.gz files
# Run this on the target Windows machine (in WSL2 or Git Bash)

set -euo pipefail

echo "Loading Docker images..."
for f in *.tar.gz; do
    echo "  Loading $f..."
    docker load -i "$f"
done
echo "All images loaded!"
docker images | grep -E "riskuw|postgres|redis|vault|prometheus|grafana|nginx|alpine"
LOADSCRIPT

chmod +x "$OUTPUT_DIR/load_images.sh"

# -----------------------------------------------------------------------------
# 5. Create Windows PowerShell Setup Script
# -----------------------------------------------------------------------------
echo ""
echo "[5/5] Creating Windows setup script..."

cat > "$OUTPUT_DIR/Setup-Demo.ps1" <<'POWERSHELL'
<#
.SYNOPSIS
    RiskUW Demo Setup for Windows (PowerShell)
.DESCRIPTION
    Sets up the complete RiskUW demo environment on Windows with Docker Desktop
#>

param(
    [string]$DemoPath = "$HOME\riskuw-liberty-demo-*"
)

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "RiskUW Liberty Demo - Windows Setup" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# Find the demo directory
$demoDir = Get-Item $DemoPath | Select-Object -First 1
if (-not $demoDir) {
    Write-Error "Demo package not found at $DemoPath"
    exit 1
}

Set-Location $demoDir.FullName
Write-Host "Working in: $demoDir" -ForegroundColor Green

# Check Docker
Write-Host "`n[1/6] Checking Docker Desktop..." -ForegroundColor Yellow
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Docker not found. Install Docker Desktop first."
    exit 1
}
docker version --format '{{.Server.Version}}'
docker compose version

# Load images
Write-Host "`n[2/6] Loading Docker images..." -ForegroundColor Yellow
if (Test-Path "load_images.sh") {
    # Use WSL2 to load
    wsl -d docker-desktop bash -c "cd '/mnt/$(pwd -W | sed 's|C:|c|' | sed 's|\\|/|g')' && bash load_images.sh"
} else {
    Write-Warning "load_images.sh not found, skipping image load"
}

# Create .env from template
Write-Host "`n[3/6] Creating .env file..." -ForegroundColor Yellow
if (-not (Test-Path ".env")) {
    Copy-Item ".env.template" ".env"
    Write-Host "  Created .env from template - EDIT IT NOW!" -ForegroundColor Red
    Write-Host "  Especially: JWT_SECRET, VAULT_TOKEN, GRAFANA_ADMIN_PASSWORD" -ForegroundColor Red
    notepad.exe "$(pwd)\.env"
} else {
    Write-Host "  .env already exists" -ForegroundColor Green
}

# Start services
Write-Host "`n[4/6] Starting services..." -ForegroundColor Yellow
docker compose pull postgres redis vault prometheus grafana 2>$null || Write-Warning "Some pulls failed (images may be loaded)"
docker compose up -d

# Wait for PostgreSQL
Write-Host "`n[5/6] Waiting for PostgreSQL..." -ForegroundColor Yellow
$timeout = 120
$start = Get-Date
while ((Get-Date) - $start).TotalSeconds -lt $timeout {
    $result = docker compose exec -T postgres pg_isready -U uw_user -d uw_platform 2>$null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep 3
    Write-Host -NoNewline "."
}
Write-Host ""

# Initialize Vault
Write-Host "`n[6/6] Initializing Vault..." -ForegroundColor Yellow
docker compose run --rm vault-init

Write-Host "`n=========================================" -ForegroundColor Cyan
Write-Host "Setup Complete!" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "`nAccess URLs:"
Write-Host "  RiskUW App:     http://localhost:3002"
Write-Host "  API Docs:       http://localhost:8001/docs"
Write-Host "  Grafana:        http://localhost:3004"
Write-Host "  Vault:          http://localhost:8200"
Write-Host "`nDemo Credentials:"
Write-Host "  Super Admin:    superadmin / SuperAdmin123!"
Write-Host "  Liberty Admin:  raman / LibertyDemo123!"
Write-Host "  Liberty UW:     liberty_uw / LibertyUW123!"
Write-Host "`nOpen the Installation Guide:"
Write-Host "  $(pwd)\RiskUW_Demo_Installation_Guide.md"
POWERSHELL

# -----------------------------------------------------------------------------
# 6. Create README
# -----------------------------------------------------------------------------
cat > "$OUTPUT_DIR/README.txt" <<'README'
============================================================
RiskUW Liberty Insurance Demo Package
============================================================

CONTENTS:
---------
- riskuw-backend-latest.tar.gz      Backend API image (~800 MB)
- riskuw-frontend-latest.tar.gz     Frontend React image (~50 MB)
- postgres-16-alpine.tar.gz         PostgreSQL 16
- redis-7-alpine.tar.gz             Redis 7
- vault-1.17.tar.gz                 HashiCorp Vault
- prometheus-v2.54.1.tar.gz         Prometheus
- grafana-11.2.1.tar.gz             Grafana
- nginx-1.27-alpine.tar.gz          Nginx
- alpine-3.19.tar.gz                Alpine Linux

- riskuw-liberty-db.sql.gz          Database with Liberty tenant data
- docker-compose.yml                Full stack orchestration
- .env.template                     Environment template (copy to .env)
- docker/                           Nginx config
- migrations/                       Database migrations (V001-V077)
- scripts/                          Utility scripts
- Dockerfile.backend                Backend build file
- Dockerfile.frontend               Frontend build file
- RiskUW_Demo_Installation_Guide.md Complete installation guide
- load_images.sh                    Linux/macOS/WSL image loader
- Setup-Demo.ps1                    Windows PowerShell setup script

QUICK START (Windows):
----------------------
1. Install Docker Desktop (enable WSL2)
2. Extract this package to a folder
3. Open PowerShell as Administrator in that folder
4. Run: .\Setup-Demo.ps1
5. Edit .env when notepad opens (set JWT_SECRET, passwords)
6. Wait for services to start
7. Open http://localhost:3002

LOGIN CREDENTIALS:
------------------
Super Admin:    superadmin / SuperAdmin123!
Liberty Admin:  raman / LibertyDemo123!
Liberty UW:     liberty_uw / LibertyUW123!

REQUIREMENTS:
-------------
- Windows 10/11 with WSL2
- Docker Desktop 4.25+
- 8 GB RAM minimum (16 GB recommended)
- 10 GB free disk space
- Optional: Ollama for LLM assessment (ollama pull qwen2.5:7b-instruct)

SUPPORT:
--------
See RiskUW_Demo_Installation_Guide.md for detailed instructions
README

# -----------------------------------------------------------------------------
# Create zip archive
# -----------------------------------------------------------------------------
echo ""
echo "Creating zip archive..."
cd "$HOME"
zip -r "$PACKAGE_DIR.zip" "$PACKAGE_DIR" -x "*/node_modules/*" "*/.git/*" "*/__pycache__/*" "*.pyc" "*/dist/*" "*/build/*" 2>/dev/null || tar -czf "$PACKAGE_DIR.tar.gz" "$PACKAGE_DIR"

echo ""
echo "========================================="
echo "Package created successfully!"
echo "========================================="
echo "Directory: $OUTPUT_DIR"
echo "Archive:   $HOME/$PACKAGE_DIR.zip (or .tar.gz)"
echo ""
echo "To distribute:"
echo "  1. Copy $PACKAGE_DIR.zip to USB/cloud"
echo "  2. Recipient extracts and runs Setup-Demo.ps1"
echo "========================================="