# RiskUW Platform — Quickstart

Complete setup guide from a fresh Hetzner server to a live demo at riskuw.online.

---

## First-time server setup (run once)

```bash
# 1. Create app user and directory
sudo useradd -m -s /bin/bash uw_user
sudo mkdir -p /opt/riskuw /var/www/riskuw /var/log/riskuw
sudo chown -R uw_user:uw_user /opt/riskuw /var/www/riskuw /var/log/riskuw

# 2. Clone repo
sudo -u uw_user git clone https://github.com/your-org/riskuw.git /opt/riskuw

# 3. Python venv
sudo -u uw_user python3 -m venv /opt/riskuw/venv
sudo -u uw_user /opt/riskuw/venv/bin/pip install -r /opt/riskuw/requirements.txt

# 4. Environment
sudo -u uw_user cp /opt/riskuw/.env.example /opt/riskuw/.env
sudo chmod 600 /opt/riskuw/.env
# → edit /opt/riskuw/.env  (DB password, JWT secret, SMTP)

# 5. Database
sudo -u postgres psql -c "CREATE USER uw_user WITH PASSWORD 'CHANGE_ME';"
sudo -u postgres psql -c "CREATE DATABASE riskuw OWNER uw_user;"
sudo -u postgres psql -c "GRANT ALL ON SCHEMA public TO uw_user;"
psql $DATABASE_URL -f /opt/riskuw/migrations/V001__initial_schema.sql
psql $DATABASE_URL -f /opt/riskuw/migrations/V002__ri_cession_trigger.sql
```

---

## Bootstrap tenant and admin user

```bash
cd /opt/riskuw

# Step 1 — Create tenant (copy the printed tenant ID)
python scripts/admin/create_tenant.py \
  --name "Your Insurance Co." \
  --code YOUR_CODE \
  --email admin@yourco.com

# Step 2 — Create admin user (paste tenant ID from step 1)
python scripts/admin/create_user.py \
  --username admin \
  --email admin@yourco.com \
  --password "S3cur3Pass!" \
  --role admin \
  --tenant-id <TENANT_UUID_FROM_STEP_1> \
  --mfa

# Step 3 — Seed demo data for pitch
python scripts/db/seed_demo_data.py --tenant-id <TENANT_UUID>
```

---

## Start services

```bash
# Install systemd units
sudo cp /opt/riskuw/systemd/riskuw-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now riskuw-api

# Verify
sudo systemctl status riskuw-api
curl http://127.0.0.1:8000/health   # → {"status": "ok"}

# Install nginx config
sudo ln -s /opt/riskuw/nginx/riskuw.conf /etc/nginx/sites-enabled/riskuw.conf
sudo nginx -t && sudo systemctl reload nginx

# TLS (first time only)
sudo certbot --nginx -d riskuw.online -d www.riskuw.online
```

---

## Deploy updates

```bash
./scripts/deploy/deploy.sh              # full deploy (backend + frontend)
./scripts/deploy/deploy.sh --skip-fe    # backend only
./scripts/deploy/deploy.sh --skip-be    # frontend only
./scripts/deploy/deploy.sh --tag v1.2.0 # specific release
```

---

## Known issues / immediate TODOs

| Priority | File | Issue |
|---|---|---|
| 🔴 CRITICAL | `scripts/admin/create_tenant.py` | Run this before ANY user login or API call |
| 🟡 HIGH | `migrations/V002__ri_cession_trigger.sql` | Run to activate auto RI cession on high face-amount approvals |
| 🟡 HIGH | `scripts/db/seed_demo_data.py` | Run before carrier demos to have realistic data |
| 🟠 MEDIUM | `backend/routers/reinsurance.py` | Manual RI cession route still needs building (auto-trigger is now in V002) |
| 🟠 MEDIUM | `backend/services/batch_processor.py` | Batch job worker — extract from Streamlit into FastAPI background task |
| 🟢 DONE | `backend/routers/product_versions.py` | Product versioning API (list, get, diff, rollback) — Sprint 3 complete |
| 🟢 DONE | `frontend/src/components/ProductVersionList.tsx` | Version history UI with diff + rollback — Sprint 3 complete |
| 🟢 DONE | `monitoring/` | Loki, Tempo, Grafana datasources, SLO dashboard, runbooks — Sprint 1 complete |
| 🟢 DONE | `backend/routers/tenants.py` + `frontend TenantAdmin` | Tenant self-service (branding, users, API keys, audit) — Sprint 2 complete |

---

## Architecture quick reference

```
riskuw.online (HTTPS)
    │
    ├── / → nginx → /var/www/riskuw/    React SPA (Vite build)
    ├── /auth /products /underwriting
    │   /queue /batch /tenants  → uvicorn :8000  FastAPI
    │                                    │
    │                              PostgreSQL :5432
    │                              (37 tables, owner: uw_user)
    │
    └── /streamlit/ → Streamlit :8501   (legacy, running in parallel)
```

---

## Table → router mapping (quick lookup)

| Table(s) | Router file |
|---|---|
| `uw_user` · `mfa_config` · `login_attempts` | `routers/auth.py` |
| `application` · `applicant_master` | `routers/underwriting.py` |
| `uw_case` · `uw_decision` · `aps_request` | `routers/queue.py` |
| `product` · `product_rules` · `product_decision_thresholds` · `product_build_table` · `product_formulas` · `product_uw_scales` · **`product_version`** | `routers/products.py` + **`routers/product_versions.py`** |
| `batch_jobs` · `batch_job_records` · `batch_recurring_schedules` | `routers/batch.py` |
| `tenant` · `system_config` · `tenant_rule_config` · **`tenant_branding`** · **`api_key`** | `routers/tenants.py` |
| `aps_request` · `letter_templates` · `physicians` | `routers/aps.py` |
| `ri_cession` · `ri_reinsurer` | `routers/reinsurance.py` |
| `user_authority_limits` | `routers/users.py` |
| `rule_bundle` · `rule_bundle_rule` | `routers/bundles.py` |

---

## Tier 3 Platform (Kubernetes, GitOps, IaC)

The platform now supports production-grade Kubernetes deployment with full GitOps, Infrastructure as Code, and observability.

### Quick Links

| Component | Documentation |
|-----------|---------------|
| **Architecture Overview** | [docs/architecture/tier3-platform.md](docs/architecture/tier3-platform.md) |
| **Kubernetes Deployment** | [docs/deployment/kubernetes.md](docs/deployment/kubernetes.md) |
| **Terraform IaC (Hetzner Cloud)** | [docs/deployment/terraform.md](docs/deployment/terraform.md) |
| **GitOps CD (ArgoCD + Argo Rollouts)** | [docs/deployment/gitops.md](docs/deployment/gitops.md) |
| **Operational Runbooks** | [docs/operations/runbooks.md](docs/operations/runbooks.md) |
| **API Versioning Policy** | [docs/api/versioning.md](docs/api/versioning.md) |
| **Security Scanning & SBOM** | [.github/workflows/security-scan.yml](.github/workflows/security-scan.yml) |
| **Helm Charts** | [helm/riskuw/](helm/riskuw/) |
| **Terraform Modules** | [terraform/modules/](terraform/modules/) |
| **ArgoCD Applications** | [argocd/applications/](argocd/applications/) |

### Quick Start (Kubernetes)

```bash
# 1. Provision infrastructure (Hetzner Cloud)
cd terraform/envs/prod
terraform init -backend-config=../../backend.hcl
terraform apply -var-file=terraform.tfvars

# 2. Get kubeconfig
terraform output -raw kubeconfig > kubeconfig.yaml
export KUBECONFIG=kubeconfig.yaml

# 3. Deploy RiskUW via Helm
cd ../../helm/riskuw
helm upgrade --install riskuw . \
  -f values-prod.yaml \
  --namespace riskuw \
  --create-namespace

# 4. Verify deployment
kubectl get pods -n riskuw
./scripts/cd/verify-health.sh production
```

### CI/CD Pipeline

```yaml
# Triggered on tag push (v*)
# .github/workflows/cd.yml
# 1. Build & Security Scan (Trivy, Syft, Cosign)
# 2. Deploy to Staging (ArgoCD auto-sync)
# 3. Canary Analysis (Argo Rollouts)
# 4. Manual Approval Gate
# 5. Promote to Production (Canary with 5% → 100%)
```

### Key Features

- **Multi-environment**: Dev (K3s), Staging (Managed K8s), Prod (Managed K8s HA)
- **Zero-trust networking**: NetworkPolicies, private subnets, mTLS ready
- **Progressive delivery**: Canary with automated metric analysis
- **Security**: Trivy + Grype scanning, Cosign signing, SBOM generation, license compliance
- **Observability**: Prometheus/Grafana, OpenTelemetry, structured JSON logging, Sentry
- **Disaster Recovery**: Velero backups, RTO 1hr / RPO 1hr (prod), monthly restore drills
- **Feature Flags**: Boolean, percentage rollout, user/tenant/role targeting
- **API Versioning**: URL-based (/api/v1/, /api/v2/), 12-month deprecation policy
