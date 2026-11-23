# RiskUW Deployment Guide — Windows Server (72.55.168.11:33899) + riskuw.online

> **Target**: Windows Server 2019/2022 + Docker Desktop / Docker Engine
> **Domain**: `riskuw.online` (A record → 72.55.168.11)
> **Access**: RDP on port 33899 (non-standard)

---

## 1. Prerequisites on Windows Server

### 1.1 RDP Access
```powershell
# From your local machine
mstsc /v:72.55.168.11:33899
# Username: Administrator (or your admin account)
```

### 1.2 Install Required Software
```powershell
# Run as Administrator in PowerShell

# 1. Enable WSL2 (for better Docker performance)
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
wsl --set-default-version 2

# 2. Install Docker Desktop for Windows
# Download from: https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe
# Or via winget:
winget install Docker.DockerDesktop

# 3. Install Git
winget install Git.Git

# 4. Install PostgreSQL client tools (optional, for direct DB access)
winget install PostgreSQL.pgAdmin4

# 5. Restart server after Docker install
Restart-Computer -Force
```

### 1.3 Verify Docker
```powershell
docker version
docker compose version
# Should show Docker Engine 24+ and Compose v2+
```

---

## 2. Clone Repository & Prepare Environment

### 2.1 Clone Code
```powershell
# On Windows Server via RDP PowerShell
cd C:\
git clone https://github.com/your-org/riskuw.git
cd riskuw
```

### 2.2 Create Production Environment File
```powershell
# Copy template and edit
copy backend\.env.example backend\.env.production

# Edit with your values (use notepad or VS Code)
notepad backend\.env.production
```

**Required `.env.production` values**:
```bash
# ─────────────────────────────────────────────────────────────
# DATABASE (use host.docker.internal for Windows host PostgreSQL)
# ─────────────────────────────────────────────────────────────
DATABASE_URL=postgresql://uw_user:CHANGE_ME_SECURE_PASSWORD@host.docker.internal:5432/riskuw
POSTGRES_HOST=host.docker.internal
POSTGRES_PORT=5432
POSTGRES_DB=riskuw
POSTGRES_USER=uw_user
POSTGRES_PASSWORD=CHANGE_ME_SECURE_PASSWORD

# ─────────────────────────────────────────────────────────────
# SECURITY — GENERATE NEW SECRETS FOR PRODUCTION!
# ─────────────────────────────────────────────────────────────
JWT_SECRET=generate-64-char-random-string-here
JWT_REFRESH_SECRET=generate-different-64-char-random-string
ENCRYPTION_KEY=generate-32-char-base64-key
API_KEY_SALT=generate-32-char-random-string

# ─────────────────────────────────────────────────────────────
# ENVIRONMENT
# ─────────────────────────────────────────────────────────────
ENVIRONMENT=production
LOG_LEVEL=INFO
LOG_FORMAT=json

# ─────────────────────────────────────────────────────────────
# CORS & DOMAIN
# ─────────────────────────────────────────────────────────────
ALLOWED_ORIGINS=https://riskuw.online,https://www.riskuw.online
VITE_API_BASE=https://riskuw.online/api

# ─────────────────────────────────────────────────────────────
# EMAIL (configure for production)
# ─────────────────────────────────────────────────────────────
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-gmail-app-password
SMTP_FROM=noreply@riskuw.online

# ─────────────────────────────────────────────────────────────
# OPTIONAL: SENTRY, VAULT, OTEL
# ─────────────────────────────────────────────────────────────
SENTRY_DSN=
VAULT_ADDR=
OTEL_EXPORTER_OTLP_ENDPOINT=
```

> **Generate secrets**:
> ```powershell
> # Run in PowerShell to generate secure random strings
> [Convert]::ToBase64String((1..64 | ForEach-Object { Get-Random -Maximum 256 }))
> ```

---

## 3. Database Setup (PostgreSQL + pgvector)

### Option A: PostgreSQL on Windows Host (Recommended for Windows)
```powershell
# 1. Download PostgreSQL 16 for Windows
# https://www.enterprisedb.com/downloads/postgres-postgresql-downloads

# 2. Install with:
#    - Port: 5432
#    - Superuser: postgres / secure_password
#    - Data directory: C:\PostgreSQL\16\data

# 3. Install pgvector extension
# Download from: https://github.com/pgvector/pgvector/releases
# Copy pgvector.dll to: C:\PostgreSQL\16\lib\
# Copy pgvector--0.7.0.sql and pgvector.control to: C:\PostgreSQL\16\share\extension\

# 4. Create database and user
psql -U postgres -c "CREATE DATABASE riskuw;"
psql -U postgres -c "CREATE USER uw_user WITH ENCRYPTED PASSWORD 'CHANGE_ME_SECURE_PASSWORD';"
psql -U postgres -c "GRANT ALL PRIVILEGES ON DATABASE riskuw TO uw_user;"
psql -U postgres -d riskuw -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql -U postgres -d riskuw -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;"
psql -U postgres -d riskuw -c "ALTER USER uw_user CREATEDB;"
```

### Option B: PostgreSQL in Docker (Alternative)
```yaml
# docker-compose.db.yml
version: '3.8'
services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_DB: riskuw
      POSTGRES_USER: uw_user
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./migrations:/docker-entrypoint-initdb.d/migrations
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U uw_user -d riskuw"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
```

```powershell
docker compose -f docker-compose.db.yml up -d
```

---

## 4. Run Migrations

```powershell
# From riskuw directory on Windows Server
cd C:\riskuw

# Apply all migrations in order
foreach ($f in Get-ChildItem migrations\V*.sql | Sort-Object Name) {
    Write-Host "Applying $($f.Name)..."
    psql -h localhost -p 5432 -U uw_user -d riskuw -f $f.FullName
}
```

> **Note**: If using Docker PostgreSQL, use `host.docker.internal` instead of `localhost` from inside containers.

---

## 5. Build & Deploy with Docker Compose

### 5.1 Production Docker Compose
```yaml
# docker-compose.prod.yml
version: '3.8'

services:
  # ─────────────────────────────────────────────────────────────
  # BACKEND API
  # ─────────────────────────────────────────────────────────────
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile.prod
    image: riskuw/backend:latest
    container_name: riskuw-backend
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - JWT_SECRET=${JWT_SECRET}
      - JWT_REFRESH_SECRET=${JWT_REFRESH_SECRET}
      - ENCRYPTION_KEY=${ENCRYPTION_KEY}
      - API_KEY_SALT=${API_KEY_SALT}
      - ENVIRONMENT=production
      - LOG_LEVEL=INFO
      - LOG_FORMAT=json
      - ALLOWED_ORIGINS=${ALLOWED_ORIGINS}
      - SMTP_HOST=${SMTP_HOST}
      - SMTP_PORT=${SMTP_PORT}
      - SMTP_USER=${SMTP_USER}
      - SMTP_PASSWORD=${SMTP_PASSWORD}
      - SMTP_FROM=${SMTP_FROM}
    ports:
      - "127.0.0.1:8000:8000"  # Only localhost, nginx will proxy
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s
    depends_on:
      - redis

  # ─────────────────────────────────────────────────────────────
  # FRONTEND (Nginx + Static Files)
  # ─────────────────────────────────────────────────────────────
  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile.prod
    image: riskuw/frontend:latest
    container_name: riskuw-frontend
    ports:
      - "127.0.0.1:5173:80"  # Only localhost
    restart: unless-stopped
    depends_on:
      - backend

  # ─────────────────────────────────────────────────────────────
  # NGINX REVERSE PROXY (SSL Termination)
  # ─────────────────────────────────────────────────────────────
  nginx:
    image: nginx:alpine
    container_name: riskuw-nginx
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/riskuw.prod.conf:/etc/nginx/nginx.conf:ro
      - ./certbot/conf:/etc/letsencrypt:ro
      - ./certbot/www:/var/www/certbot:ro
    restart: unless-stopped
    depends_on:
      - backend
      - frontend

  # ─────────────────────────────────────────────────────────────
  # REDIS (for rate limiting, sessions, caching)
  # ─────────────────────────────────────────────────────────────
  redis:
    image: redis:7-alpine
    container_name: riskuw-redis
    command: redis-server --appendonly yes --maxmemory 256mb --maxmemory-policy allkeys-lru
    volumes:
      - redis_data:/data
    ports:
      - "127.0.0.1:6379:6379"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 3

  # ─────────────────────────────────────────────────────────────
  # CERTBOT (Auto SSL Renewal)
  # ─────────────────────────────────────────────────────────────
  certbot:
    image: certbot/certbot
    container_name: riskuw-certbot
    volumes:
      - ./certbot/conf:/etc/letsencrypt
      - ./certbot/www:/var/www/certbot
    entrypoint: "/bin/sh -c 'trap exit TERM; while :; do certbot renew; sleep 12h & wait $${!}; done'"

volumes:
  redis_data:
```

### 5.2 Backend Dockerfile.prod
```dockerfile
# backend/Dockerfile.prod
FROM python:3.11-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code
COPY . .

# Non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Use gunicorn for production
CMD ["gunicorn", "main:app", "--workers", "4", "--worker-class", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-"]
```

### 5.3 Frontend Dockerfile.prod
```dockerfile
# frontend/Dockerfile.prod
FROM node:20-alpine AS builder

WORKDIR /app
COPY package*.json ./
RUN npm ci

COPY . .
ARG VITE_API_BASE=https://riskuw.online/api
ENV VITE_API_BASE=$VITE_API_BASE
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.frontend.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

### 5.4 Frontend Nginx Config
```nginx
# frontend/nginx.frontend.conf
server {
    listen 80;
    server_name localhost;
    root /usr/share/nginx/html;
    index index.html;

    # SPA fallback
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Cache static assets
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # API proxy to backend (if needed for same-origin)
    location /api/ {
        proxy_pass http://host.docker.internal:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### 5.5 Production Nginx Config (SSL + Reverse Proxy)
```nginx
# nginx/riskuw.prod.conf
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /var/run/nginx.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for"';

    access_log /var/log/nginx/access.log main;

    sendfile on;
    tcp_nopush on;
    tcp_nodelay on;
    keepalive_timeout 65;
    types_hash_max_size 2048;

    # Gzip
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css text/xml text/javascript application/javascript application/xml+rss application/json;

    # Upstream backends
    upstream backend {
        server host.docker.internal:8000;
        keepalive 32;
    }

    upstream frontend {
        server host.docker.internal:5173;
        keepalive 32;
    }

    # ─────────────────────────────────────────────────────────────
    # HTTP → HTTPS Redirect
    # ─────────────────────────────────────────────────────────────
    server {
        listen 80;
        server_name riskuw.online www.riskuw.online;

        # ACME challenge for Let's Encrypt
        location /.well-known/acme-challenge/ {
            root /var/www/certbot;
        }

        # Redirect all other traffic to HTTPS
        location / {
            return 301 https://$server_name$request_uri;
        }
    }

    # ─────────────────────────────────────────────────────────────
    # HTTPS Server
    # ─────────────────────────────────────────────────────────────
    server {
        listen 443 ssl http2;
        server_name riskuw.online www.riskuw.online;

        # SSL Certificates (Let's Encrypt)
        ssl_certificate /etc/letsencrypt/live/riskuw.online/fullchain.pem;
        ssl_certificate_key /etc/letsencrypt/live/riskuw.online/privkey.pem;

        # SSL Security
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512:ECDHE-RSA-AES256-GCM-SHA384:DHE-RSA-AES256-GCM-SHA384;
        ssl_prefer_server_ciphers off;
        ssl_session_cache shared:SSL:10m;
        ssl_session_timeout 10m;

        # Security Headers
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
        add_header X-Frame-Options DENY always;
        add_header X-Content-Type-Options nosniff always;
        add_header X-XSS-Protection "1; mode=block" always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
        add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline' fonts.googleapis.com; font-src 'self' fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self' https://riskuw.online;" always;

        # ─────────────────────────────────────────────────────────────
        # API Routes → Backend
        # ─────────────────────────────────────────────────────────────
        location /api/ {
            proxy_pass http://backend/;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_cache_bypass $http_upgrade;
            proxy_read_timeout 120s;
            proxy_send_timeout 120s;

            # CORS headers (backup, backend also sets these)
            add_header Access-Control-Allow-Origin "https://riskuw.online" always;
            add_header Access-Control-Allow-Methods "GET, POST, PUT, DELETE, OPTIONS" always;
            add_header Access-Control-Allow-Headers "Authorization, Content-Type, X-Requested-With" always;
            add_header Access-Control-Allow-Credentials "true" always;

            if ($request_method = 'OPTIONS') {
                add_header Access-Control-Allow-Origin "https://riskuw.online";
                add_header Access-Control-Allow-Methods "GET, POST, PUT, DELETE, OPTIONS";
                add_header Access-Control-Allow-Headers "Authorization, Content-Type, X-Requested-With";
                add_header Access-Control-Allow-Credentials "true";
                add_header Content-Length 0;
                add_header Content-Type text/plain;
                return 204;
            }
        }

        # ─────────────────────────────────────────────────────────────
        # Frontend (SPA) → All other routes
        # ─────────────────────────────────────────────────────────────
        location / {
            proxy_pass http://frontend/;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_cache_bypass $http_upgrade;

            # SPA fallback handled by frontend nginx
        }

        # ─────────────────────────────────────────────────────────────
        # Health Check (no auth)
        # ─────────────────────────────────────────────────────────────
        location /health {
            proxy_pass http://backend/health;
            access_log off;
        }
    }
}
```

---

## 6. SSL Certificate Setup (Let's Encrypt)

### 6.1 Initial Certificate Generation
```powershell
# Create directories
mkdir certbot\conf, certbot\www -Force

# Run certbot to get initial cert
docker run --rm -it `
  -v ${PWD}/certbot/conf:/etc/letsencrypt `
  -v ${PWD}/certbot/www:/var/www/certbot `
  certbot/certbot certonly --webroot `
  --webroot-path=/var/www/certbot `
  --email your-email@domain.com `
  --agree-tos --no-eff-email `
  -d riskuw.online -d www.riskuw.online
```

### 6.2 Verify Certificates
```powershell
ls certbot\conf\live\riskuw.online\
# Should show: cert.pem, chain.pem, fullchain.pem, privkey.pem
```

---

## 7. DNS Configuration

In your domain registrar (where `riskuw.online` is registered):

| Type | Name | Value | TTL |
|------|------|-------|-----|
| A | @ | 72.55.168.11 | 300 |
| A | www | 72.55.168.11 | 300 |
| CAA | @ | 0 issue "letsencrypt.org" | 300 |

> **Verify**: `nslookup riskuw.online` should return `72.55.168.11`

---

## 8. Data Migration (from Dev to Prod)

### 8.1 Export Dev Data
```bash
# On your development machine
pg_dump -h localhost -p 5433 -U uw_user -d riskuw \
  --no-owner --no-privileges --clean --if-exists \
  -t uw_user -t uw_formula -t uw_formula_step \
  -t uw_reference_table -t uw_reference_table_row \
  -t uw_medical_standard -t uw_medical_standard_rule -t uw_medical_standard_range \
  -t uw_product -t uw_product_version -t uw_product_rule \
  -t uw_rate_scale -t uw_rate_scale_band \
  -t uw_sar_benefit -t uw_sar_risk_group -t uw_sar_exposure_group \
  -t uw_system_config -t uw_audit_log \
  > riskuw_dev_data.sql
```

### 8.2 Import to Production
```powershell
# On Windows Server
psql -h localhost -p 5432 -U uw_user -d riskuw -f riskuw_dev_data.sql
```

### 8.3 Or: Seed Fresh Production Data
```powershell
# Run migrations (already done in step 4)
# Then run seed scripts
psql -h localhost -p 5432 -U uw_user -d riskuw -f backend/scripts/seed_demo_tenant.sql
psql -h localhost -p 5432 -U uw_user -d riskuw -f backend/scripts/seed_medical_standards.sql
psql -h localhost -p 5432 -U uw_user -d riskuw -f backend/scripts/seed_reference_tables.sql
```

---

## 9. Deploy & Start Services

```powershell
cd C:\riskuw

# Build images
docker compose -f docker-compose.prod.yml build --no-cache

# Start services
docker compose -f docker-compose.prod.yml up -d

# Check status
docker compose -f docker-compose.prod.yml ps

# View logs
docker compose -f docker-compose.prod.yml logs -f backend
docker compose -f docker-compose.prod.yml logs -f nginx
```

### 9.1 Verify Deployment
```powershell
# Health checks
curl -k https://localhost/health
curl -k https://localhost/api/health

# Frontend
curl -k https://localhost/ | head -20

# API test
curl -k -X POST https://localhost/api/auth/login `
  -H "Content-Type: application/json" `
  -d '{"username":"admin","password":"TestPass123!"}'
```

---

## 10. Firewall & Windows Security

```powershell
# Run as Administrator

# Allow HTTP/HTTPS inbound
New-NetFirewallRule -DisplayName "RiskUW HTTP" -Direction Inbound -LocalPort 80 -Protocol TCP -Action Allow
New-NetFirewallRule -DisplayName "RiskUW HTTPS" -Direction Inbound -LocalPort 443 -Protocol TCP -Action Allow

# Allow RDP (your custom port)
New-NetFirewallRule -DisplayName "RiskUW RDP" -Direction Inbound -LocalPort 33899 -Protocol TCP -Action Allow

# Block direct backend/frontend ports from external
# (Docker already binds to 127.0.0.1, but double-check)
```

---

## 11. Monitoring & Maintenance

### 11.1 Health Check Script
```powershell
# C:\riskuw\health_check.ps1
$checks = @(
    @{ Name="Backend API"; Url="https://riskuw.online/health"; Expect=200 },
    @{ Name="Frontend"; Url="https://riskuw.online/"; Expect=200 },
    @{ Name="Auth"; Url="https://riskuw.online/api/auth/login"; Method="POST"; Body='{"username":"admin","password":"TestPass123!"}'; Expect=200 }
)

foreach ($c in $checks) {
    try {
        if ($c.Method) {
            $r = Invoke-WebRequest -Uri $c.Url -Method $c.Method -Body $c.Body -ContentType "application/json" -UseBasicParsing -TimeoutSec 10
        } else {
            $r = Invoke-WebRequest -Uri $c.Url -UseBasicParsing -TimeoutSec 10
        }
        $status = if ($r.StatusCode -eq $c.Expect) "✅ PASS" else "❌ FAIL (HTTP $($r.StatusCode))"
    } catch {
        $status = "❌ FAIL ($($_.Exception.Message))"
    }
    Write-Host "$($c.Name): $status"
}
```

### 11.2 Backup Script
```powershell
# C:\riskuw\backup.ps1
$date = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = "C:\backups\riskuw"
New-Item -ItemType Directory -Force -Path $backupDir

# Database backup
pg_dump -h localhost -p 5432 -U uw_user -d riskuw `
  --no-owner --no-privileges --clean --if-exists `
  > "$backupDir\riskuw_db_$date.sql"

# Compress
Compress-Archive -Path "$backupDir\riskuw_db_$date.sql" -DestinationPath "$backupDir\riskuw_db_$date.zip"
Remove-Item "$backupDir\riskuw_db_$date.sql"

# Keep last 7 days
Get-ChildItem "$backupDir\riskuw_db_*.zip" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 7 | Remove-Item

Write-Host "Backup completed: $backupDir\riskuw_db_$date.zip"
```

### 11.3 Schedule via Task Scheduler
```powershell
# Daily backup at 2 AM
$action = New-ScheduledTaskAction -Execute "PowerShell.exe" -Argument "-File C:\riskuw\backup.ps1"
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
Register-ScheduledTask -Action $action -Trigger $trigger -TaskName "RiskUW Daily Backup" -Description "Daily database backup"

# Health check every 5 minutes
$action2 = New-ScheduledTaskAction -Execute "PowerShell.exe" -Argument "-File C:\riskuw\health_check.ps1"
$trigger2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration ([TimeSpan]::MaxValue)
Register-ScheduledTask -Action $action2 -Trigger $trigger2 -TaskName "RiskUW Health Check" -Description "Health check every 5 minutes"
```

---

## 12. Troubleshooting

| Issue | Solution |
|-------|----------|
| `host.docker.internal` not resolving | Use `docker run --add-host=host.docker.internal:host-gateway` or use actual Windows IP |
| SSL cert errors | Check `certbot/logs`, ensure ports 80/443 open, DNS propagated |
| Backend 502 | Check `docker logs riskuw-backend`, verify DATABASE_URL, run migrations |
| CORS errors | Verify `ALLOWED_ORIGINS` in .env matches `https://riskuw.online` |
| Frontend blank | Check browser console, verify `VITE_API_BASE=https://riskuw.online/api` |
| DB connection refused | Ensure PostgreSQL allows connections from Docker (pg_hba.conf), check firewall |

---

## 13. Quick Reference Commands

```powershell
# View all logs
docker compose -f docker-compose.prod.yml logs -f --tail=100

# Restart single service
docker compose -f docker-compose.prod.yml restart backend

# Rebuild and deploy
docker compose -f docker-compose.prod.yml build --no-cache backend && docker compose -f docker-compose.prod.yml up -d backend

# Shell into backend
docker exec -it riskuw-backend bash

# Database shell
docker exec -it riskuw-postgres psql -U uw_user -d riskuw
# Or from host:
psql -h localhost -p 5432 -U uw_user -d riskuw

# Renew SSL manually
docker compose -f docker-compose.prod.yml run --rm certbot certbot renew --force-renewal
docker compose -f docker-compose.prod.yml exec nginx nginx -s reload

# Check disk space
Get-CimInstance Win32_LogicalDisk | Select-Object DeviceID, @{Name="FreeGB";Expression={"{0:N2}" -f ($_.FreeSpace/1GB)}}, @{Name="TotalGB";Expression={"{0:N2}" -f ($_.Size/1GB)}}
```

---

## 14. Security Checklist (Post-Deploy)

- [ ] Change all default passwords (admin, database, Redis)
- [ ] Enable MFA for admin users
- [ ] Configure rate limiting (already in middleware)
- [ ] Set up SIEM log forwarding (nginx → syslog)
- [ ] Enable audit logging (already in backend)
- [ ] Schedule daily DB backups (step 11.2)
- [ ] Test disaster recovery (restore from backup)
- [ ] Monitor SSL expiry (certbot auto-renews, but verify)
- [ ] Set up uptime monitoring (UptimeRobot, Pingdom, etc.)
- [ ] Document runbooks for common operations

---

## Appendix: File Structure on Server

```
C:\riskuw\
├── backend\
│   ├── .env.production
│   ├── Dockerfile.prod
│   └── requirements.txt
├── frontend\
│   ├── Dockerfile.prod
│   └── nginx.frontend.conf
├── nginx\
│   └── riskuw.prod.conf
├── certbot\
│   ├── conf\live\riskuw.online\ (SSL certs)
│   └── www\ (ACME challenges)
├── migrations\V*.sql
├── docker-compose.prod.yml
├── health_check.ps1
├── backup.ps1
└── DEPLOYMENT_WINDOWS_SERVER.md  (this file)
```

---

**Support**: For issues, check logs first: `docker compose -f docker-compose.prod.yml logs -f [service]`

**Last Updated**: 2026-11-21
**Version**: 1.0