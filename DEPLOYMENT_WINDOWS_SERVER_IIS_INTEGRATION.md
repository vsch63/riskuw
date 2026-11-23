# RiskUW Deployment — Windows Server with IIS Integration

> **Target**: Windows Server 2019/2022 + Docker Desktop + **Existing IIS on ports 80/443**  
> **Domain**: `riskuw.online` (A record → 72.55.168.11)  
> **Existing Sites**: `teluguepeople.com`, `pelicanvalley.net` (served by IIS)  
> **Strategy**: IIS acts as SSL termination + reverse proxy; RiskUW runs in Docker on localhost ports only

---

## 1. Prerequisites on Windows Server

### 1.1 RDP Access
```powershell
mstsc /v:72.55.168.11:33899
# Username: Administrator
```

### 1.2 Install Required Software
```powershell
# Run as Administrator in PowerShell

# 1. Enable WSL2
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
wsl --set-default-version 2

# 2. Install Docker Desktop for Windows
winget install Docker.DockerDesktop

# 3. Install Git
winget install Git.Git

# 4. Install URL Rewrite + ARR (for IIS reverse proxy)
# Download & install:
#   https://www.iis.net/downloads/microsoft/url-rewrite
#   https://www.iis.net/downloads/microsoft/application-request-routing

# 5. Restart after Docker install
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
cd C:\
git clone https://github.com/your-org/riskuw.git
cd riskuw
```

### 2.2 Create Production Environment File
```powershell
copy backend\.env.example backend\.env.production
notepad backend\.env.production
```

**Required `.env.production` values:**
```bash
# ─────────────────────────────────────────────────────────────
# DATABASE (PostgreSQL on Windows host)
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
# CORS & DOMAIN — IIS handles SSL, so use https://riskuw.online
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

**Generate secrets:**
```powershell
# Run in PowerShell
[Convert]::ToBase64String((1..64 | ForEach-Object { Get-Random -Maximum 256 }))
```

---

## 3. Database Setup (PostgreSQL + pgvector on Windows Host)

### 3.1 Install PostgreSQL 16 for Windows
1. Download: https://www.enterprisedb.com/downloads/postgres-postgresql-downloads
2. Install with:
   - Port: **5432**
   - Superuser: `postgres` / secure_password
   - Data directory: `C:\PostgreSQL\16\data`

### 3.2 Install pgvector Extension
1. Download: https://github.com/pgvector/pgvector/releases
2. Copy `pgvector.dll` to: `C:\PostgreSQL\16\lib\`
3. Copy `pgvector--0.7.0.sql` and `pgvector.control` to: `C:\PostgreSQL\16\share\extension\`

### 3.3 Create Database & User
```powershell
psql -U postgres -c "CREATE DATABASE riskuw;"
psql -U postgres -c "CREATE USER uw_user WITH ENCRYPTED PASSWORD 'CHANGE_ME_SECURE_PASSWORD';"
psql -U postgres -c "GRANT ALL PRIVILEGES ON DATABASE riskuw TO uw_user;"
psql -U postgres -d riskuw -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql -U postgres -d riskuw -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;"
psql -U postgres -d riskuw -c "ALTER USER uw_user CREATEDB;"
```

### 3.4 Configure PostgreSQL for Docker Connections
Edit `C:\PostgreSQL\16\data\pg_hba.conf`:
```
# Allow connections from Docker (host.docker.internal resolves to host IP)
host    all             all             172.17.0.0/16           md5
host    all             all             172.18.0.0/16           md5
host    all             all             172.19.0.0/16           md5
host    all             all             172.20.0.0/16           md5
host    all             all             172.21.0.0/16           md5
host    all             all             172.22.0.0/16           md5
host    all             all             172.23.0.0/16           md5
host    all             all             172.24.0.0/16           md5
host    all             all             172.25.0.0/16           md5
host    all             all             172.26.0.0/16           md5
host    all             all             172.27.0.0/16           md5
host    all             all             172.28.0.0/16           md5
host    all             all             172.29.0.0/16           md5
host    all             all             172.30.0.0/16           md5
host    all             all             172.31.0.0/16           md5
```
Restart PostgreSQL service:
```powershell
Restart-Service postgresql-x64-16
```

---

## 4. Run Migrations
```powershell
cd C:\riskuw
foreach ($f in Get-ChildItem migrations\V*.sql | Sort-Object Name) {
    Write-Host "Applying $($f.Name)..."
    psql -h localhost -p 5432 -U uw_user -d riskuw -f $f.FullName
}
```

---

## 5. SSL Certificate for riskuw.online

### Option A: Certbot on Windows (Recommended)
```powershell
# Install certbot: https://certbot.eff.org/instructions?ws=iis&os=windows
# Or via chocolatey: choco install certbot

# Create webroot folder for ACME challenges
New-Item -ItemType Directory -Force -Path "C:\riskuw\frontend\dist\.well-known\acme-challenge"

# Get certificate
certbot certonly --webroot -w "C:\riskuw\frontend\dist" -d riskuw.online -d www.riskuw.online

# Certs saved to: C:\Certbot\live\riskuw.online\
```

### Option B: Use Guide's Docker Certbot (then import to IIS)
```powershell
# Create directories
mkdir certbot\conf, certbot\www -Force

# Run certbot in Docker
docker run --rm -it `
  -v ${PWD}/certbot/conf:/etc/letsencrypt `
  -v ${PWD}/certbot/www:/var/www/certbot `
  certbot/certbot certonly --webroot `
  --webroot-path=/var/www/certbot `
  --email your-email@domain.com `
  --agree-tos --no-eff-email `
  -d riskuw.online -d www.riskuw.online

# Export to PFX for IIS import
# (requires openssl)
openssl pkcs12 -export -out riskuw.online.pfx `
  -inkey certbot/conf/live/riskuw.online/privkey.pem `
  -in certbot/conf/live/riskuw.online/fullchain.pem `
  -certfile certbot/conf/live/riskuw.online/chain.pem `
  -passout pass:your-pfx-password

# Import PFX in IIS Manager → Server Certificates → Import
```

---

## 6. IIS Configuration

### 6.1 Enable ARR Proxy
```powershell
# Enable Application Request Routing proxy
Set-WebConfigurationProperty -pspath 'MACHINE/WEBROOT/APPHOST' -filter "system.webServer/proxy" -name "enabled" -value "True"
```

### 6.2 Create RiskUW IIS Site
```powershell
# Create site (dummy physical path - we proxy everything)
New-Website -Name "RiskUW" -Port 8080 -PhysicalPath "C:\riskuw\frontend\dist" -HostHeader "riskuw.online"

# Add HTTPS binding AFTER certificate is imported
# Find cert thumbprint:
$cert = Get-ChildItem Cert:\LocalMachine\My | Where-Object {$_.Subject -like "*riskuw.online*"} | Select-Object -First 1
$cert.Thumbprint

# Bind HTTPS (replace THUMBPRINT)
netsh http add sslcert ipport=0.0.0.0:443 certhash=THUMBPRINT appid="{12345678-1234-1234-1234-123456789012}"
New-WebBinding -Name "RiskUW" -IP "*" -Port 443 -HostHeader "riskuw.online" -Protocol https
```

### 6.3 Configure Reverse Proxy (web.config)
Create `C:\riskuw\frontend\dist\web.config`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <system.webServer>
    <rewrite>
      <rules>
        <!-- API → Backend (port 8000) -->
        <rule name="Proxy API to Backend" stopProcessing="true">
          <match url="^api/(.*)" />
          <action type="Rewrite" url="http://localhost:8000/{R:1}" />
          <serverVariables>
            <set name="HTTP_X_FORWARDED_FOR" value="{REMOTE_ADDR}" />
            <set name="HTTP_X_FORWARDED_PROTO" value="https" />
            <set name="HTTP_HOST" value="riskuw.online" />
          </serverVariables>
        </rule>

        <!-- SPA fallback → Frontend (port 5173) -->
        <rule name="Proxy SPA to Frontend" stopProcessing="true">
          <match url="(.*)" />
          <conditions>
            <add input="{REQUEST_FILENAME}" matchType="IsFile" negate="true" />
            <add input="{REQUEST_FILENAME}" matchType="IsDirectory" negate="true" />
            <add input="{REQUEST_URI}" pattern="^api/" negate="true" />
          </conditions>
          <action type="Rewrite" url="http://localhost:5173/{R:1}" />
          <serverVariables>
            <set name="HTTP_X_FORWARDED_FOR" value="{REMOTE_ADDR}" />
            <set name="HTTP_X_FORWARDED_PROTO" value="https" />
            <set name="HTTP_HOST" value="riskuw.online" />
          </serverVariables>
        </rule>
      </rules>
      <outboundRules>
        <rule name="Fix Location Header" preCondition="IsRedirect">
          <match serverVariable="RESPONSE_LOCATION" pattern="^http://localhost:(8000|5173)(.*)" />
          <action type="Rewrite" value="https://riskuw.online{R:2}" />
        </rule>
        <preConditions>
          <preCondition name="IsRedirect">
            <add input="{RESPONSE_STATUS}" pattern="301|302|307|308" />
          </preCondition>
        </preConditions>
      </outboundRules>
    </rewrite>
    <proxy enabled="true" preserveHostHeader="false" reverseRewriteHostInResponseHeaders="true" />
  </system.webServer>
</configuration>
```

**Allow server variables in IIS:**
```powershell
# Allow X-Forwarded-* headers to be set
Set-WebConfigurationProperty -pspath 'MACHINE/WEBROOT/APPHOST/RiskUW' -filter "system.webServer/rewrite/allowedServerVariables" -name "." -value @{name="HTTP_X_FORWARDED_FOR";name="HTTP_X_FORWARDED_PROTO";name="HTTP_HOST"}
```

---

## 7. Docker Compose (Backend + Frontend + Redis ONLY — No nginx)

Create `docker-compose.prod.yml`:
```yaml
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
      - "127.0.0.1:8000:8000"  # Only localhost, IIS proxies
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
  # FRONTEND (Nginx + Static Files) — serves on port 5173
  # ─────────────────────────────────────────────────────────────
  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile.prod
    image: riskuw/frontend:latest
    container_name: riskuw-frontend
    ports:
      - "127.0.0.1:5173:80"  # Only localhost, IIS proxies
    restart: unless-stopped
    depends_on:
      - backend

  # ─────────────────────────────────────────────────────────────
  # REDIS (rate limiting, sessions, caching)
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

volumes:
  redis_data:
```

---

## 8. Build & Deploy
```powershell
cd C:\riskuw

# Build images (first time or after code changes)
docker compose -f docker-compose.prod.yml build --no-cache

# Start services
docker compose -f docker-compose.prod.yml up -d

# Check status
docker compose -f docker-compose.prod.yml ps

# View logs
docker compose -f docker-compose.prod.yml logs -f backend
docker compose -f docker-compose.prod.yml logs -f frontend
```

---

## 9. Verify Deployment
```powershell
# Backend health (direct)
curl http://localhost:8000/health

# Backend health (via IIS proxy)
curl -k https://riskuw.online/health
curl -k https://riskuw.online/api/health

# Frontend (via IIS proxy)
curl -k https://riskuw.online/ | head -20

# API test
curl -k -X POST https://riskuw.online/api/auth/login `
  -H "Content-Type: application/json" `
  -d '{"username":"admin","password":"TestPass123!"}'
```

**Browser test:** Open `https://riskuw.online` — should load the RiskUW SPA.

---

## 10. Firewall (Only if Needed)
```powershell
# IIS already uses 80/443 — no new rules needed for RiskUW
# Docker ports (8000, 5173, 6379) are bound to 127.0.0.1 only — not exposed externally

# Verify existing rules cover 80/443:
Get-NetFirewallRule -DisplayName "*HTTP*","*HTTPS*" | Select-Object DisplayName, Enabled, Action, Direction, LocalPort
```

---

## 11. Monitoring & Maintenance

### 11.1 Health Check Script
Create `C:\riskuw\health_check.ps1`:
```powershell
$checks = @(
    @{ Name="Backend API (direct)"; Url="http://localhost:8000/health"; Expect=200 },
    @{ Name="Backend API (via IIS)"; Url="https://riskuw.online/api/health"; Expect=200 },
    @{ Name="Frontend (via IIS)"; Url="https://riskuw.online/"; Expect=200 },
    @{ Name="Auth"; Url="https://riskuw.online/api/auth/login"; Method="POST"; Body='{"username":"admin","password":"TestPass123!"}'; Expect=200 }
)

foreach ($c in $checks) {
    try {
        if ($c.Method) {
            $r = Invoke-WebRequest -Uri $c.Url -Method $c.Method -Body $c.Body -ContentType "application/json" -UseBasicParsing -TimeoutSec 10 -SkipCertificateCheck
        } else {
            $r = Invoke-WebRequest -Uri $c.Url -UseBasicParsing -TimeoutSec 10 -SkipCertificateCheck
        }
        $status = if ($r.StatusCode -eq $c.Expect) "✅ PASS" else "❌ FAIL (HTTP $($r.StatusCode))"
    } catch {
        $status = "❌ FAIL ($($_.Exception.Message))"
    }
    Write-Host "$($c.Name): $status"
}
```

### 11.2 Backup Script
Create `C:\riskuw\backup.ps1`:
```powershell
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

## 12. Quick Reference Commands
```powershell
# View all logs
docker compose -f docker-compose.prod.yml logs -f --tail=100

# Restart single service
docker compose -f docker-compose.prod.yml restart backend

# Rebuild and deploy backend
docker compose -f docker-compose.prod.yml build --no-cache backend && docker compose -f docker-compose.prod.yml up -d backend

# Shell into backend
docker exec -it riskuw-backend bash

# Database shell (from host)
psql -h localhost -p 5432 -U uw_user -d riskuw

# Renew SSL (certbot)
certbot renew --force-renewal
# Then restart IIS to pick up new cert
iisreset

# Check disk space
Get-CimInstance Win32_LogicalDisk | Select-Object DeviceID, @{Name="FreeGB";Expression={"{0:N2}" -f ($_.FreeSpace/1GB)}}, @{Name="TotalGB";Expression={"{0:N2}" -f ($_.Size/1GB)}}
```

---

## 13. Security Checklist (Post-Deploy)
- [ ] Change all default passwords (admin, database, Redis)
- [ ] Enable MFA for admin users
- [ ] Configure rate limiting (already in middleware)
- [ ] Set up SIEM log forwarding (IIS → syslog)
- [ ] Enable audit logging (already in backend)
- [ ] Schedule daily DB backups (step 11.2)
- [ ] Test disaster recovery (restore from backup)
- [ ] Monitor SSL expiry (certbot auto-renews, but verify)
- [ ] Set up uptime monitoring (UptimeRobot, Pingdom, etc.)
- [ ] Document runbooks for common operations

---

## 14. File Structure on Server
```
C:\riskuw\
├── backend\
│   ├── .env.production
│   ├── Dockerfile.prod
│   └── requirements.txt
├── frontend\
│   ├── Dockerfile.prod
│   └── dist\web.config          # IIS reverse proxy rules
├── migrations\V*.sql
├── docker-compose.prod.yml      # NO nginx service
├── health_check.ps1
├── backup.ps1
├── certbot\                     # If using Docker certbot
│   ├── conf\live\riskuw.online\
│   └── www\
└── DEPLOYMENT_WINDOWS_SERVER_IIS_INTEGRATION.md  (this file)
```

---

## 15. Troubleshooting

| Issue | Solution |
|-------|----------|
| IIS 502/503 proxy error | Check backend/frontend containers running: `docker ps`; verify ports 8000/5173 listening: `netstat -ano \| findstr "8000\|5173"` |
| CORS errors | Verify `ALLOWED_ORIGINS=https://riskuw.online,https://www.riskuw.online` in `.env.production` |
| Frontend blank / 404 on refresh | Ensure `web.config` SPA fallback rule exists; check IIS URL Rewrite module installed |
| API calls fail | Check `VITE_API_BASE=https://riskuw.online/api` in `.env.production`; rebuild frontend |
| SSL cert not trusted | Verify cert bound to port 443 in IIS: `netsh http show sslcert` |
| DB connection refused | Check `pg_hba.conf` allows Docker subnets; PostgreSQL service running |
| `host.docker.internal` not resolving | Use actual Windows host IP in `DATABASE_URL` instead |
| ARR proxy not working | Verify "Enable proxy" checked in IIS → Server → Application Request Routing → Server Proxy Settings |

---

## 16. Architecture Summary

```
┌─────────────────────────────────────────────────────────────┐
│                    WINDOWS SERVER (72.55.168.11)            │
│                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐  │
│  │ telugue-     │    │ pelican-     │    │ riskuw.online│  │
│  │ people.com   │    │ valley.net   │    │ (RiskUW)     │  │
│  │ :80/:443     │    │ :80/:443     │    │ :80/:443     │  │
│  └──────┬───────┘    └──────┬───────┘    └──────┬───────┘  │
│         │                   │                   │          │
│         └───────────────────┼───────────────────┘          │
│                             ▼                              │
│                    ┌────────────────┐                      │
│                    │      IIS       │                      │
│                    │  (SSL Term +   │                      │
│                    │   Reverse      │                      │
│                    │   Proxy)       │                      │
│                    └───────┬────────┘                      │
│                            │                               │
│              ┌─────────────┴─────────────┐                 │
│              ▼                           ▼                 │
│     ┌─────────────────┐         ┌─────────────────┐        │
│     │  Backend API    │         │  Frontend SPA   │        │
│     │  (Docker)       │         │  (Docker)       │        │
│     │  localhost:8000 │         │  localhost:5173 │        │
│     └─────────────────┘         └─────────────────┘        │
│              │                           │                 │
│              └─────────────┬─────────────┘                 │
│                            ▼                               │
│                   ┌─────────────────┐                      │
│                   │   PostgreSQL    │                      │
│                   │   (Windows)     │                      │
│                   │   :5432         │                      │
│                   └─────────────────┘                      │
│                            │                               │
│                   ┌─────────────────┐                      │
│                   │     Redis       │                      │
│                   │  (Docker)       │                      │
│                   │  localhost:6379 │                      │
│                   └─────────────────┘                      │
└─────────────────────────────────────────────────────────────┘
```

---

**Last Updated**: 2026-11-22  
**Version**: 2.0 (IIS Integration Edition)  
**Support**: Check logs first: `docker compose -f docker-compose.prod.yml logs -f [service]`