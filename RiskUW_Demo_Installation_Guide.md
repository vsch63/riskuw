# RiskUW Demo Installation Guide for Liberty Insurance

## Overview
This guide provides complete instructions to run the RiskUW underwriting platform demo on a Windows laptop using Docker Desktop. The demo includes the full underwriting engine, rules engine, XGBoost ML scoring, and claims transparency workspace.

---

## Prerequisites

### Hardware Requirements
- **RAM**: Minimum 8 GB (16 GB recommended)
- **CPU**: 4+ cores
- **Disk**: 10 GB free space
- **OS**: Windows 10/11 Pro/Enterprise (for WSL2) or Windows 10/11 Home (with WSL2 enabled)

### Software Requirements
1. **Docker Desktop for Windows** (v4.25+)
2. **Git for Windows** (optional, for cloning)
3. **WSL2** (Windows Subsystem for Linux 2) - enabled by Docker Desktop

---

## Step 1: Install Docker Desktop

### Download
1. Go to: https://www.docker.com/products/docker-desktop/
2. Download **Docker Desktop for Windows** (installer ~600 MB)
3. Run installer → Accept defaults → **Enable WSL2** when prompted
4. **Restart Windows** after installation

### Verify Installation
```powershell
# Open PowerShell as Administrator
docker version
docker compose version
# Should show Docker version 24.x+ and Compose v2.x+
```

### Configure Docker Desktop
1. Open Docker Desktop → Settings (gear icon)
2. **Resources → Advanced**:
   - CPUs: 4+
   - Memory: 6 GB+ (8 GB recommended)
   - Swap: 2 GB
   - Disk: 64 GB+
3. **Resources → WSL Integration**: Enable for your default distro
4. **General**: ✓ "Use Docker Compose V2"
5. Click **Apply & Restart**

---

## Step 2: Get the Demo Package

### Option A: Docker Images (Recommended for Demo)
Your colleague will provide you with a `.tar` file containing pre-built images:
- `riskuw-backend-latest.tar` (~800 MB)
- `riskuw-frontend-latest.tar` (~50 MB)

### Option B: Full Source Code (If Building)
```powershell
git clone <repository-url> riskuw-demo
cd riskuw-demo
```

---

## Step 3: Load Docker Images (If Provided as .tar)

```powershell
# Load backend image
docker load -i riskuw-backend-latest.tar

# Load frontend image
docker load -i riskuw-frontend-latest.tar

# Verify loaded
docker images | findstr riskuw
# Should show:
# vsch63/riskuw-backend   latest   ...
# riskuw-frontend         latest   ...
```

---

## Step 4: Configure Environment

### Create `.env` File
Create a file named `.env` in the project root:

```env
# ==========================================
# RiskUW Demo - Liberty Insurance Tenant
# ==========================================

# Database (PostgreSQL)
DB_USER=uw_user
DB_PASSWORD=uw_password_change_in_prod
DB_NAME=uw_platform

# JWT Secret (generate once: python -c "import secrets; print(secrets.token_hex(32))")
JWT_SECRET=your-64-char-hex-secret-here

# Environment
ENVIRONMENT=production
MFA_ENFORCED=false

# Vault (for secrets management)
VAULT_ADDR=http://vault:8200
VAULT_TOKEN=dev-root-token-change-in-prod
VAULT_KV_MOUNT=secret
VAULT_KV_PATH_PREFIX=riskuw

# Grafana
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=grafana-admin-change-me
GRAFANA_ROOT_URL=http://localhost:3004

# Ollama (for local LLM - connects to host's Ollama)
OLLAMA_HOST=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:7b-instruct

# Backup
BACKUP_RETENTION_DAYS=14
```

### Generate JWT Secret
```powershell
# Run in PowerShell
python -c "import secrets; print(secrets.token_hex(32))"
# Copy output to JWT_SECRET in .env
```

---

## Step 5: Start the Platform

### Navigate to Project Directory
```powershell
cd C:\path\to\riskuw-demo
```

### Start All Services
```powershell
# Pull external images (PostgreSQL, Redis, Vault, Prometheus, Grafana)
docker compose pull postgres redis vault prometheus grafana

# Start the stack
docker compose up -d

# Watch logs
docker compose logs -f
```

### Expected Startup Sequence
1. **PostgreSQL** (port 5433) - Runs migrations automatically (~30s)
2. **Redis** (port 6380) - Ready immediately
3. **Vault** (port 8200) - Initializes and unseals (~20s)
4. **FastAPI** (port 8001) - Starts API server (~15s)
5. **Worker** - Background job processor
6. **Frontend** (port 3002) - Nginx serves React app
7. **Prometheus** (port 9091) - Metrics collection
8. **Grafana** (port 3004) - Dashboards
9. **Backup Cron** - Daily backups at 2 AM

### Verify All Containers Running
```powershell
docker compose ps
# All should show "Up" or "healthy"
```

---

## Step 6: Initialize Vault (First Time Only)

```powershell
# Run vault initialization script
docker compose run --rm vault-init

# This creates:
# - KV secrets engine at 'secret/riskuw'
# - Demo credentials and API keys
```

---

## Step 7: Access the Demo

### Frontend Application
**URL**: http://localhost:3002

### API Documentation
**URL**: http://localhost:8001/docs

### Grafana Dashboards
**URL**: http://localhost:3004
- Username: `admin`
- Password: from `.env` (GRAFANA_ADMIN_PASSWORD)

### Vault UI
**URL**: http://localhost:8200
- Token: `dev-root-token-change-in-prod` (from `.env`)

---

## Step 8: Login Credentials

### Super Admin (Platform Owner)
- **Username**: `superadmin`
- **Password**: `SuperAdmin123!`
- **Role**: `super_admin`
- **Access**: All tenants, tenant management, billing

### Liberty Tenant Admin (Your Demo User)
- **Username**: `raman`
- **Password**: `LibertyDemo123!`
- **Role**: `admin`
- **Tenant**: `liberty`
- **Access**: Full tenant administration

### Liberty Underwriter
- **Username**: `liberty_uw`
- **Password**: `LibertyUW123!`
- **Role**: `underwriter`
- **Tenant**: `liberty`
- **Access**: Evaluate, queue, cases

> **Note**: These users are created by the demo seed script. If they don't exist, run:
> ```powershell
> docker compose exec fastapi python scripts/seed_demo_users.py
> ```

---

## Step 9: Demo Scenario Walkthrough

### 1. Evaluate an Application
1. Login as `raman` / `LibertyDemo123!`
2. Go to **Evaluate** (⚡ icon)
3. Fill in applicant details:
   - Applicant Ref: `LIB-DEMO-001`
   - Age: `35`
   - Gender: `MALE`
   - Product: `IND-TERM-20` (Individual Term 20yr)
   - Face Amount: `1000000`
   - Coverage Term: `20`
4. Add agent/broker details (new feature):
   - Agent ID: `AGT-LIB-001`
   - Agent Name: `Raman Sharma`
   - Agent Code: `RAM001`
5. Click **Evaluate**
6. View **three AI assessments simultaneously**:
   - 📋 **Rules Engine** (Teal) - Business rules outcome
   - 🤖 **XGBoost ML** (Blue) - Automated ML scoring
   - 🧠 **LLM (Ollama)** (Purple) - On-demand LLM assessment

### 2. Process Through Workbench
1. Go to **Workbench** (🛠️ icon)
2. See the case in **UW Queue**
3. Assign to yourself → Review → Decide
4. Case moves to **Policy Admin Queue**

### 3. Issue Policy
1. Go to **Policy Admin** → Process the case
2. Policy issued with number like `RUW-26-000005`
3. View in **Claims Workspace** for traceability

---

## Step 10: Optional - Local Ollama for LLM

For the **LLM Assessment** (purple panel) to work, install Ollama on Windows:

```powershell
# 1. Download from https://ollama.com/download/windows
# 2. Install Ollama
# 3. Pull the model
ollama pull qwen2.5:7b-instruct

# 4. Verify
ollama run qwen2.5:7b-instruct "Hello"
```

The Docker container connects to host Ollama via `host.docker.internal:11434`.

---

## Troubleshooting

### Containers Won't Start
```powershell
# Check logs
docker compose logs postgres
docker compose logs fastapi

# Common fix: restart Docker Desktop, then
docker compose down -v
docker compose up -d
```

### Port Conflicts
If ports 3002, 5433, 6380, 8001, 8200, 9091, 3004 are in use:
- Stop conflicting services
- Or modify `docker-compose.yml` ports section

### Database Connection Failed
```powershell
# Verify PostgreSQL is healthy
docker compose exec postgres pg_isready -U uw_user -d uw_platform

# Check migrations ran
docker compose logs postgres | findstr "migration"
```

### Frontend Shows Blank Page
```powershell
# Rebuild frontend
docker compose build --no-cache frontend
docker compose up -d frontend
```

### LLM (Ollama) Times Out
- Ensure Ollama is running on host: `ollama serve`
- Check model exists: `ollama list`
- Increase timeout in `docker-compose.yml` for fastapi service

---

## Demo Data Reset

To reset to clean demo state:
```powershell
# WARNING: Deletes all data!
docker compose down -v
docker compose up -d
# Re-run vault-init
docker compose run --rm vault-init
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Windows Host (Laptop)                    │
├─────────────────────────────────────────────────────────────┤
│  Docker Desktop (WSL2)                                      │
│  ┌──────────────┐ ┌──────────────┐ ┌────────────────────┐  │
│  │  Frontend    │ │   FastAPI    │ │      Worker        │  │
│  │  (nginx:3002)│ │  (8001)      │ │  (job queue)       │  │
│  └──────┬───────┘ └──────┬───────┘ └────────────────────┘  │
│         │                │                                    │
│  ┌──────┴────────────────┴──────────────┐                   │
│  │         Shared Network                │                   │
│  ├──────────────┬────────────┬──────────┤                   │
│  │ PostgreSQL   │   Redis    │  Vault   │                   │
│  │   (5433)     │   (6380)   │  (8200)  │                   │
│  ├──────────────┼────────────┼──────────┤                   │
│  │ Prometheus   │  Grafana   │  Backup  │                   │
│  │   (9091)     │   (3004)   │  (cron)  │                   │
│  └──────────────┴────────────┴──────────┘                   │
└─────────────────────────────────────────────────────────────┘
        │
        ▼ (host.docker.internal:11434)
┌─────────────────────────────────────────────────────────────┐
│  Ollama (on Windows host) - qwen2.5:7b-instruct            │
└─────────────────────────────────────────────────────────────┘
```

---

## Support Contacts

| Issue | Contact |
|-------|---------|
| Platform bugs | Your colleague (RiskUW team) |
| Docker issues | Docker Desktop documentation |
| Ollama setup | https://github.com/ollama/ollama |
| Demo scenarios | This guide + in-app help |

---

## Quick Reference Card

| Service | URL | Credentials |
|---------|-----|-------------|
| **RiskUW App** | http://localhost:3002 | `raman` / `LibertyDemo123!` |
| **API Docs** | http://localhost:8001/docs | Same as app |
| **Grafana** | http://localhost:3004 | `admin` / `GRAFANA_ADMIN_PASSWORD` |
| **Vault** | http://localhost:8200 | Token: `dev-root-token-change-in-prod` |
| **PostgreSQL** | localhost:5432 | `uw_user` / `uw_password_change_in_prod` |

| Command | Purpose |
|---------|---------|
| `docker compose up -d` | Start all services |
| `docker compose down` | Stop services (keep data) |
| `docker compose down -v` | Stop + delete all data |
| `docker compose logs -f` | Follow all logs |
| `docker compose restart fastapi` | Restart API only |
| `docker compose exec fastapi bash` | Shell into API container |

---

## Appendix: Liberty Tenant Configuration

The demo includes a pre-configured **Liberty** tenant with:

| Setting | Value |
|---------|-------|
| Tenant Code | `liberty` |
| Plan Tier | `enterprise` |
| Max Users | `50` |
| Max Decisions/Month | `10000` |
| Products | `IND-TERM-20`, `GRP-TERM-1`, `WHOLE-LIFE-10` |
| Rules | Age loading, smoker loading, medical UW scales |
| Formulas | `BASE_PREMIUM`, `BENEFIT_AMOUNT` for all products |
| Reinsurance | Treaty `LIB-RET-001` (retention 50L, limit 5Cr) |

---

*Document Version: 1.0 | Generated for Liberty Insurance Demo | RiskUW Platform*