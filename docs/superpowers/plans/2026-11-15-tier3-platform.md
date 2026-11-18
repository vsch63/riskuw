# Tier 3 Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Tier 3 platform infrastructure: K8s/Helm charts, IaC (Terraform), CD/canary deployments, image scanning/SBOM, feature flags, and API versioning for enterprise-grade RiskUW deployment.

**Architecture:** Declarative infrastructure-as-code with GitOps workflow. Helm charts for Kubernetes deployment, Terraform for cloud resources (Hetzner/VM), ArgoCD/Flux for GitOps CD, Trivy/Syft for image scanning and SBOM generation, LaunchDarkly-style feature flags, and semantic API versioning with backwards compatibility.

**Tech Stack:**
- Kubernetes (K3s on Hetzner or EKS/GKE)
- Helm 3 for packaging
- Terraform for IaC
- ArgoCD for GitOps CD
- Trivy + Syft for vulnerability scanning + SBOM
- OpenFeature / custom feature flag service
- FastAPI versioning via URL path (/api/v1/, /api/v2/)

**Spec:** Enterprise roadmap (Tier 3) + existing docker-compose as reference for service definitions

## Global Constraints

- All configurations via environment variables (no hardcoded secrets)
- Helm values.yaml for each environment (dev, staging, prod)
- Terraform state stored remotely (S3/GCS + DynamoDB locking)
- CD pipeline: build → scan → sign → deploy to staging → canary → promote
- SBOM in SPDX/JSON format, stored as artifact
- Feature flags: default OFF, gradual rollout, kill switch
- API versioning: URL-based (/api/v1/), header-based fallback, 12-month deprecation policy

## Review Focus

1. **Secrets in Helm values** — no plaintext secrets in git; use SealedSecrets or External Secrets Operator
2. **Terraform drift** — plan must show no drift before apply; state locking required
3. **Canary rollout safety** — metric-based automatic rollback on error rate / latency spike
4. **SBOM completeness** — all transitive dependencies included; license compliance checked
5. **Feature flag leakage** — flags not accidentally enabled in prod without rollout plan

---

### Task 1: Kubernetes Helm Charts

**Files:**
- Create: `helm/riskuw/Chart.yaml`
- Create: `helm/riskuw/values.yaml`
- Create: `helm/riskuw/values-dev.yaml`
- Create: `helm/riskuw/values-staging.yaml`
- Create: `helm/riskuw/values-prod.yaml`
- Create: `helm/riskuw/templates/deployment-backend.yaml`
- Create: `helm/riskuw/templates/deployment-frontend.yaml`
- Create: `helm/riskuw/templates/deployment-worker.yaml`
- Create: `helm/riskuw/templates/statefulset-postgres.yaml`
- Create: `helm/riskuw/templates/statefulset-redis.yaml`
- Create: `helm/riskuw/templates/statefulset-vault.yaml`
- Create: `helm/riskuw/templates/service.yaml`
- Create: `helm/riskuw/templates/ingress.yaml`
- Create: `helm/riskuw/templates/configmap.yaml`
- Create: `helm/riskuw/templates/secret.yaml`
- Create: `helm/riskuw/templates/hpa.yaml`
- Create: `helm/riskuw/templates/pdb.yaml`
- Create: `helm/riskuw/templates/servicemonitor.yaml`
- Create: `helm/riskuw/templates/networkpolicy.yaml`
- Create: `helm/riskuw/templates/rbac.yaml`
- Test: `helm/riskuw/values-test.yaml` (for CI testing)

**Interfaces:**
- Consumes: Docker images from CI (riskuw-backend, riskuw-frontend)
- Produces: Deployable Helm chart with all RiskUW services

- [ ] **Step 1: Create Chart.yaml with metadata**
```yaml
apiVersion: v2
name: riskuw
description: RiskUW Insurance Underwriting Platform
type: application
version: 0.1.0
appVersion: "1.0.0"
keywords: [insurance, underwriting, risk]
maintainers:
  - name: RiskUW Team
    email: platform@riskuw.com
```

- [ ] **Step 2: Create values.yaml with global defaults**
```yaml
global:
  imageRegistry: "ghcr.io"
  imagePullSecrets: ["ghcr-secret"]
  domain: "riskuw.example.com"
  tlsEnabled: true
  environment: "production"

backend:
  replicaCount: 3
  image: "riskuw-backend"
  tag: "latest"
  resources:
    limits: { cpu: "1000m", memory: "1Gi" }
    requests: { cpu: "250m", memory: "512Mi" }
  env:
    ENVIRONMENT: "production"
    LOG_FORMAT: "json"
    PROMETHEUS_ENABLED: "true"
    OTEL_EXPORTER_OTLP_ENDPOINT: "http://tempo:4317"
  autoscaling:
    enabled: true
    minReplicas: 3
    maxReplicas: 10
    targetCPUUtilization: 70

frontend:
  replicaCount: 2
  image: "riskuw-frontend"
  tag: "latest"
  resources:
    limits: { cpu: "500m", memory: "512Mi" }
    requests: { cpu: "100m", memory: "128Mi" }

worker:
  replicaCount: 2
  image: "riskuw-backend"
  tag: "latest"
  command: ["python3", "-m", "services.job_queue"]
  resources:
    limits: { cpu: "1000m", memory: "1Gi" }
    requests: { cpu: "250m", memory: "512Mi" }

postgres:
  enabled: true
  image: "postgres:16-alpine"
  persistence:
    size: "50Gi"
    storageClass: "fast-ssd"
  resources:
    limits: { cpu: "2000m", memory: "4Gi" }
    requests: { cpu: "500m", memory: "2Gi" }

redis:
  enabled: true
  image: "redis:7-alpine"
  persistence:
    size: "10Gi"
    storageClass: "fast-ssd"

vault:
  enabled: true
  image: "hashicorp/vault:1.17"
  persistence:
    size: "10Gi"
  injector:
    enabled: true

prometheus:
  enabled: true
  retention: "30d"
  storage: "50Gi"

grafana:
  enabled: true
  persistence:
    size: "10Gi"

ingress:
  className: "nginx"
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
    nginx.ingress.kubernetes.io/proxy-body-size: "50m"
  hosts:
    - host: "riskuw.example.com"
      paths:
        - path: "/"
          pathType: Prefix
          service: frontend
        - path: "/api"
          pathType: Prefix
          service: backend
  tls:
    - secretName: riskuw-tls
      hosts: ["riskuw.example.com"]

networkPolicies:
  enabled: true

podDisruptionBudgets:
  enabled: true
  minAvailable: 50%
```

- [ ] **Step 3: Create backend deployment template**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "riskuw.fullname" . }}-backend
  labels: {{- include "riskuw.labels" . | nindent 4 }}
spec:
  replicas: {{ .Values.backend.replicaCount }}
  selector:
    matchLabels: {{- include "riskuw.selectorLabels" . | nindent 6 }}
      component: backend
  template:
    metadata:
      labels: {{- include "riskuw.selectorLabels" . | nindent 8 }}
        component: backend
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8000"
        prometheus.io/path: "/metrics"
    spec:
      serviceAccountName: {{ include "riskuw.serviceAccountName" . }}
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        fsGroup: 1000
      containers:
        - name: backend
          image: "{{ .Values.global.imageRegistry }}/{{ .Values.backend.image }}:{{ .Values.backend.tag }}"
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 8000
              protocol: TCP
          envFrom:
            - configMapRef:
                name: {{ include "riskuw.fullname" . }}-config
            - secretRef:
                name: {{ include "riskuw.fullname" . }}-secrets
          env:
            {{- range $key, $value := .Values.backend.env }}
            - name: {{ $key }}
              value: "{{ $value }}"
            {{- end }}
          resources: {{- toYaml .Values.backend.resources | nindent 12 }}
          livenessProbe:
            httpGet: { path: /health, port: http }
            initialDelaySeconds: 30
            periodSeconds: 10
          readinessProbe:
            httpGet: { path: /health, port: http }
            initialDelaySeconds: 5
            periodSeconds: 5
          lifecycle:
            preStop:
              exec:
                command: ["/bin/sh", "-c", "sleep 10"]
```

- [ ] **Step 4: Create ConfigMap and Secret templates with all env vars**
- [ ] **Step 5: Create HPA for backend, worker, frontend**
- [ ] **Step 6: Create PodDisruptionBudgets for HA**
- [ ] **Step 7: Create NetworkPolicies for zero-trust**
- [ ] **Step 8: Create ServiceMonitors for Prometheus scraping**
- [ ] **Step 9: Create ingress with TLS and path routing**
- [ ] **Step 10: Create environment-specific values files (dev, staging, prod)**
- [ ] **Step 11: Test chart with `helm template` and `helm lint`**
- [ ] **Step 12: Commit**

```bash
git add helm/riskuw/
git commit -m "feat: add Helm charts for RiskUW platform (Tier 3)"
```

---

### Task 2: Terraform IaC for Cloud Infrastructure

**Files:**
- Create: `terraform/main.tf`
- Create: `terraform/variables.tf`
- Create: `terraform/outputs.tf`
- Create: `terraform/versions.tf`
- Create: `terraform/modules/vpc/main.tf`
- Create: `terraform/modules/kubernetes/main.tf`
- Create: `terraform/modules/database/main.tf`
- Create: `terraform/modules/storage/main.tf`
- Create: `terraform/modules/dns/main.tf`
- Create: `terraform/modules/monitoring/main.tf`
- Create: `terraform/envs/dev/main.tf`
- Create: `terraform/envs/staging/main.tf`
- Create: `terraform/envs/prod/main.tf`
- Create: `terraform/backend.hcl` (remote state config)

**Interfaces:**
- Consumes: Cloud provider credentials (Hetzner/AWS/GCP)
- Produces: VPC, K8s cluster, managed DB, Redis, object storage, DNS, monitoring

- [ ] **Step 1: Create versions.tf with provider requirements**
```hcl
terraform {
  required_version = ">= 1.6"
  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "~> 1.45"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.32"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.11"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
  backend "s3" {
    bucket         = "riskuw-terraform-state"
    key            = "prod/terraform.tfstate"
    region         = "eu-central-1"
    encrypt        = true
    dynamodb_table = "terraform-locks"
  }
}
```

- [ ] **Step 2: Create VPC module (Hetzner networks + subnets)**
- [ ] **Step 3: Create Kubernetes module (K3s on Hetzner or managed EKS/GKE)**
- [ ] **Step 4: Create Database module (managed Postgres or self-hosted with backup)**
- [ ] **Step 5: Create Storage module (S3-compatible for backups, SBOM artifacts)**
- [ ] **Step 6: Create DNS module (Route53/Cloudflare for riskuw.example.com)**
- [ ] **Step 7: Create Monitoring module (managed Prometheus/Grafana or self-hosted)**
- [ ] **Step 8: Create environment-specific configurations**
- [ ] **Step 9: Test with `terraform plan` (dry-run)**
- [ ] **Step 10: Commit**

```bash
git add terraform/
git commit -m "feat: add Terraform IaC for cloud infrastructure (Tier 3)"
```

---

### Task 3: GitOps CD Pipeline with ArgoCD

**Files:**
- Create: `argocd/applications/riskuw-dev.yaml`
- Create: `argocd/applications/riskuw-staging.yaml`
- Create: `argocd/applications/riskuw-prod.yaml`
- Create: `argocd/projects/riskuw.yaml`
- Create: `.github/workflows/cd.yml`
- Create: `scripts/cd/promote.sh`

**Interfaces:**
- Consumes: Helm chart from Task 1, container images from CI
- Produces: Automated deployment to dev → staging → prod with canary

- [ ] **Step 1: Create ArgoCD Project for RiskUW**
```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: riskuw
  namespace: argocd
spec:
  description: RiskUW Platform
  sourceRepos:
    - "https://github.com/org/riskuw"
  destinations:
    - namespace: riskuw-dev
      server: https://kubernetes.default.svc
    - namespace: riskuw-staging
      server: https://kubernetes.default.svc
    - namespace: riskuw-prod
      server: https://kubernetes.default.svc
  clusterResourceWhitelist:
    - group: ""
      kind: "Namespace"
  namespaceResourceWhitelist:
    - group: ""
      kind: "*"
```

- [ ] **Step 2: Create Application for dev (auto-sync)**
- [ ] **Step 3: Create Application for staging (manual sync + canary)**
- [ ] **Step 4: Create Application for prod (manual sync + approval)**
- [ ] **Step 5: Create CD workflow (build → scan → sign → deploy)**
```yaml
name: CD Pipeline
on:
  workflow_dispatch:
    inputs:
      environment:
        type: choice
        options: [staging, prod]
      version:
        type: string
        required: true
  push:
    tags: ["v*"]
jobs:
  build-and-scan:
    # ... build, trivy scan, syft SBOM, cosign sign
  deploy-staging:
    needs: build-and-scan
    if: github.event.inputs.environment == 'staging' || startsWith(github.ref, 'refs/tags/v')
    # ... helm upgrade --install --namespace riskuw-staging
    # ... canary analysis via Argo Rollouts or Flagger
  deploy-prod:
    needs: deploy-staging
    if: github.event.inputs.environment == 'prod'
    environment: production
    # ... manual approval gate
    # ... promote canary to 100%
```

- [ ] **Step 6: Create canary analysis with Argo Rollouts**
- [ ] **Step 7: Create promotion script for manual prod promotion**
- [ ] **Step 8: Test CD pipeline end-to-end**
- [ ] **Step 9: Commit**

```bash
git add argocd/ .github/workflows/cd.yml scripts/cd/
git commit -m "feat: add GitOps CD pipeline with ArgoCD and canary (Tier 3)"
```

---

### Task 4: Image Scanning + SBOM Generation

**Files:**
- Create: `.github/workflows/security-scan.yml` (enhancement)
- Create: `scripts/sbom/generate.sh`
- Create: `scripts/sbom/verify.sh`
- Create: `.trivyignore` (for known acceptable vulns)
- Create: `scripts/scan/container-scan.sh`

**Interfaces:**
- Consumes: Built container images
- Produces: SARIF reports, SBOM (SPDX/JSON), signed attestations

- [ ] **Step 1: Enhance CI with Trivy scanner (filesystem + image)**
- [ ] **Step 2: Add Syft SBOM generation for each image**
```bash
syft packages riskuw-backend:{{sha}} -o spdx-json > sbom-backend.spdx.json
syft packages riskuw-frontend:{{sha}} -o spdx-json > sbom-frontend.spdx.json
```
- [ ] **Step 3: Add Cosign signing for images and SBOMs**
```bash
cosign sign --yes riskuw-backend:{{sha}}
cosign attest --predicate sbom-backend.spdx.json --type spdx riskuw-backend:{{sha}}
```
- [ ] **Step 4: Add license scanning (FOSSA/license-checker)**
- [ ] **Step 5: Create SBOM verification script for policy enforcement**
- [ ] **Step 6: Upload SBOMs as GitHub release artifacts**
- [ ] **Step 7: Configure Trivy ignore for known false positives**
- [ ] **Step 8: Commit**

```bash
git add .github/workflows/security-scan.yml scripts/sbom/ .trivyignore
git commit -m "feat: add image scanning, SBOM generation, and signing (Tier 3)"
```

---

### Task 5: Feature Flag System

**Files:**
- Create: `backend/services/feature_flags.py`
- Create: `backend/routers/feature_flags.py`
- Create: `backend/tests/test_feature_flags.py`
- Create: `migrations/V083__feature_flags.sql`
- Create: `frontend/src/hooks/useFeatureFlag.ts`
- Create: `frontend/src/context/FeatureFlagContext.tsx`
- Modify: `backend/main.py` (add feature flag middleware)
- Modify: `frontend/src/main.tsx` (wrap with provider)

**Interfaces:**
- Consumes: PostgreSQL for flag storage, Redis for caching
- Produces: Admin API for flag management, client SDK for evaluation

- [ ] **Step 1: Create migration for feature_flags table**
```sql
CREATE TABLE feature_flags (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  key VARCHAR(100) UNIQUE NOT NULL,
  name VARCHAR(200) NOT NULL,
  description TEXT,
  enabled BOOLEAN DEFAULT FALSE,
  rollout_percentage INTEGER DEFAULT 0 CHECK (rollout_percentage BETWEEN 0 AND 100),
  targeting_rules JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  created_by UUID REFERENCES uw_user(id)
);
CREATE INDEX idx_feature_flags_key ON feature_flags(key);
```

- [ ] **Step 2: Create feature flag service with evaluation logic**
```python
# Supports: boolean, percentage rollout, user targeting, tenant targeting
async def is_enabled(flag_key: str, context: FlagContext) -> bool
async def get_variant(flag_key: str, context: FlagContext) -> str
```

- [ ] **Step 3: Create admin REST API (CRUD + bulk operations)**
- [ ] **Step 4: Create FastAPI dependency for flag injection**
- [ ] **Step 5: Create frontend React context + hook**
- [ ] **Step 6: Add feature flag middleware for automatic context**
- [ ] **Step 7: Write unit + integration tests**
- [ ] **Step 8: Commit**

```bash
git add backend/services/feature_flags.py backend/routers/feature_flags.py backend/tests/test_feature_flags.py migrations/V083__feature_flags.sql frontend/src/hooks/useFeatureFlag.ts frontend/src/context/FeatureFlagContext.tsx
git commit -m "feat: add feature flag system (Tier 3)"
```

---

### Task 6: API Versioning

**Files:**
- Create: `backend/api/v1/__init__.py`
- Create: `backend/api/v2/__init__.py`
- Create: `backend/middleware/api_version.py`
- Modify: `backend/main.py` (mount versioned routers)
- Modify: `backend/routers/*.py` (organize by version)
- Create: `frontend/src/api/versioned-client.ts`
- Create: `docs/api/versioning.md`

**Interfaces:**
- Consumes: Existing routers
- Produces: Versioned API endpoints with deprecation headers

- [ ] **Step 1: Create API version middleware (extract version from URL/header)**
- [ ] **Step 2: Restructure routers into v1/ and v2/ packages**
- [ ] **Step 3: Mount versioned routers in main.py**
```python
app.include_router(v1_router, prefix="/api/v1")
app.include_router(v2_router, prefix="/api/v2")
# Legacy support
app.include_router(legacy_router, prefix="/api")
```
- [ ] **Step 4: Add deprecation headers (Sunset, Link, Deprecation)**
- [ ] **Step 5: Create versioned API client for frontend**
- [ ] **Step 6: Document versioning policy (12-month support)**
- [ ] **Step 7: Commit**

```bash
git add backend/api/ backend/middleware/api_version.py backend/main.py frontend/src/api/versioned-client.ts docs/api/versioning.md
git commit -m "feat: add API versioning with deprecation policy (Tier 3)"
```

---

### Task 7: Integration Testing & Documentation

**Files:**
- Create: `docs/architecture/tier3-platform.md`
- Create: `docs/deployment/kubernetes.md`
- Create: `docs/deployment/terraform.md`
- Create: `docs/deployment/gitops.md`
- Create: `docs/operations/runbooks.md`
- Modify: `README.md` (add Tier 3 section)

- [ ] **Step 1: Write architecture decision records (ADRs) for key choices**
- [ ] **Step 2: Document Kubernetes deployment procedures**
- [ ] **Step 3: Document Terraform workflow (plan/apply/destroy)**
- [ ] **Step 4: Document GitOps promotion process**
- [ ] **Step 5: Create operational runbooks (scale, rollback, disaster recovery)**
- [ ] **Step 6: Update README with Tier 3 overview**
- [ ] **Step 7: Run full integration test (deploy to dev cluster)**
- [ ] **Step 8: Commit**

```bash
git add docs/ README.md
git commit -m "docs: add Tier 3 platform documentation and runbooks"
```

---

## Execution Notes

**Order:** Tasks 1-2 can run in parallel (Helm + Terraform are independent). Tasks 3-6 depend on 1-2. Task 7 last.

**Models:** 
- Tasks 1, 2, 3 (infrastructure): standard model
- Tasks 4, 5, 6 (code): standard model
- Task 7 (documentation): cheap model

**Gates:** Each task requires `helm lint`, `terraform validate`, or `pytest` pass before commit.