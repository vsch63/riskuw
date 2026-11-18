# RiskUW Tier 3 Platform Architecture

## Overview

This document describes the Tier 3 platform architecture for RiskUW, covering Kubernetes deployment, Infrastructure as Code, GitOps CI/CD, security scanning, feature flags, and API versioning.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           RiskUW Tier 3 Platform                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                 │
│  │   GitHub     │    │   ArgoCD     │    │  Kubernetes  │                 │
│  │   (Source)   │───▶│  (GitOps)    │───▶│  (Hetzner)   │                 │
│  └──────────────┘    └──────────────┘    └──────────────┘                 │
│         │                   │                   │                          │
│         ▼                   ▼                   ▼                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                 │
│  │  CI/CD       │    │  Helm Chart  │    │  Services    │                 │
│  │  (GitHub     │    │  (riskuw)    │    │  (Backend,   │                 │
│  │   Actions)   │    │              │    │   Frontend,  │                 │
│  └──────────────┘    └──────────────┘    │   Worker)    │                 │
│         │                   │             └──────────────┘                 │
│         ▼                   ▼                   │                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                 │
│  │  Security    │    │  Terraform   │    │  Infra       │                 │
│  │  (Trivy,     │    │  (Hetzner    │    │  (Postgres,  │                 │
│  │   Syft,      │    │   Cloud)     │    │   Redis,     │                 │
│  │   Cosign)    │    │              │    │   Vault,     │                 │
│  └──────────────┘    └──────────────┘    │   MinIO,     │                 │
│                                           │   Prometheus,│                 │
│                                           │   Grafana)   │                 │
│                                           └──────────────┘                 │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Component Architecture

### 1. Kubernetes Helm Charts (`helm/riskuw/`)

**Structure:**
```
helm/riskuw/
├── Chart.yaml              # Chart metadata
├── values.yaml             # Production defaults
├── values-dev.yaml         # Development overrides
├── values-staging.yaml     # Staging overrides
├── values-prod.yaml        # Production overrides
├── values-test.yaml        # CI test overrides
└── templates/
    ├── _helpers.tpl        # Template helpers
    ├── configmap.yaml      # Non-sensitive config
    ├── secret.yaml         # Sensitive config (External Secrets)
    ├── deployment-backend.yaml
    ├── deployment-frontend.yaml
    ├── deployment-worker.yaml
    ├── statefulset-postgres.yaml
    ├── statefulset-redis.yaml
    ├── statefulset-vault.yaml
    ├── service.yaml
    ├── ingress.yaml
    ├── hpa.yaml            # Horizontal Pod Autoscaler
    ├── pdb.yaml            # Pod Disruption Budget
    ├── servicemonitor.yaml # Prometheus scraping
    ├── networkpolicy.yaml  # Zero-trust networking
    └── rbac.yaml           # Service accounts, roles
```

**Key Features:**
- **Security Context**: `runAsNonRoot: true`, `runAsUser: 1000`, `fsGroup: 1000`
- **Resource Management**: Defined limits/requests for all containers
- **Autoscaling**: HPA with CPU-based scaling (min 3, max 10 replicas)
- **Zero-Trust**: NetworkPolicies enabled by default
- **Observability**: ServiceMonitors for Prometheus, structured logging
- **High Availability**: PDBs with `minAvailable: 50%`
- **Secrets Management**: External Secrets Operator integration

### 2. Terraform Infrastructure (`terraform/`)

**Module Structure:**
```
terraform/
├── main.tf                 # Root module orchestration
├── versions.tf             # Provider requirements
├── variables.tf            # Input variables
├── outputs.tf              # Output values
├── backend.hcl             # Remote state config
├── terraform.tfvars.example
├── modules/
│   ├── vpc/                # Hetzner Cloud Network + subnets
│   ├── kubernetes/         # K3s or managed k8s cluster
│   ├── database/           # PostgreSQL + Redis (managed/self-hosted)
│   ├── storage/            # S3-compatible (MinIO for dev)
│   ├── dns/                # Cloudflare DNS records
│   └── monitoring/         # Prometheus + Grafana servers
└── envs/
    ├── dev/                # dev environment (K3s, self-hosted DB)
    ├── staging/            # staging (managed k8s, managed DB)
    └── prod/               # prod (managed k8s, managed DB, HA)
```

**Environment Specifications:**

| Component | Dev | Staging | Production |
|-----------|-----|---------|------------|
| Kubernetes | K3s (cx21 x1) | Managed (cx31 x2) | Managed (cx42 x3) |
| PostgreSQL | Self-hosted (cx31) | Managed (db1-4-8) | Managed (db1-8-16) |
| Redis | Self-hosted (cx21) | Managed (db1-2-4) | Managed (db1-2-4) |
| Monitoring | Self-hosted (7d retention) | Self-hosted (14d) | Self-hosted (30d) |
| Backups | 7 days | 14 days | 30 days |

**State Management:**
- Remote state in S3 (`riskuw-terraform-state`)
- DynamoDB locking (`terraform-locks`)
- Per-environment state keys (`dev/`, `staging/`, `prod/`)

### 3. GitOps CI/CD (`argocd/`, `.github/workflows/cd.yml`)

**ArgoCD Applications:**
- `riskuw-dev` - Auto-sync, self-heal, prune
- `riskuw-staging` - Manual sync, canary analysis
- `riskuw-prod` - Manual sync, approval gate, canary promotion

**CD Pipeline Flow:**
```
┌─────────┐    ┌─────────┐    ┌─────────────┐    ┌─────────┐    ┌─────────┐
│  Push   │───▶│  Build  │───▶│  Security   │───▶│ Deploy  │───▶│ Canary  │
│  Tag    │    │  Images │    │  Scan       │    │ Staging │    │ Analysis│
└─────────┘    └─────────┘    └─────────────┘    └─────────┘    └─────────┘
                                                                  │
                                                                  ▼
                                                          ┌─────────────┐
                                                          │  Approval   │
                                                          │  Gate       │
                                                          └─────────────┘
                                                                  │
                                                                  ▼
                                                          ┌─────────────┐
                                                          │  Promote    │
                                                          │  to Prod    │
                                                          └─────────────┘
```

**Canary Strategy (Argo Rollouts):**
- **Staging**: 10% → 30% → 50% → 70% → 90% → 100% (5 min pauses)
- **Production**: 5% → 15% → 30% → 50% → 70% → 90% → 100% (10-30 min pauses)
- **Metrics**: Success rate ≥ 99%, P95 latency ≤ 2s, Error budget ≤ 1%

### 4. Security Scanning & SBOM (`.github/workflows/security-scan.yml`)

**Pipeline Stages:**
1. **Trivy Filesystem Scan** - Source code vulnerabilities
2. **Trivy Image Scan** - Container image vulnerabilities (HIGH/CRITICAL)
3. **Syft SBOM Generation** - SPDX + CycloneDX formats
4. **Cosign Signing** - Image signatures + SBOM attestations
5. **License Compliance** - Disallowed licenses (GPL-3.0, AGPL-3.0, SSPL-1.0)
6. **Grype Scan** - Additional vulnerability scanner

**Artifacts:**
- SARIF reports → GitHub Security tab
- SBOMs (SPDX + CycloneDX) → GitHub Release artifacts
- Signed attestations → Cosign transparency log

### 5. Feature Flag System (`backend/services/feature_flags.py`)

**Data Model:**
```sql
CREATE TABLE feature_flags (
    id UUID PRIMARY KEY,
    key VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    enabled BOOLEAN DEFAULT FALSE,
    rollout_percentage INTEGER DEFAULT 0 CHECK (0-100),
    targeting_rules JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Targeting Capabilities:**
- Boolean on/off
- Percentage rollout (consistent hashing)
- User ID targeting
- Email targeting
- Role targeting
- Tenant targeting
- Custom attribute targeting

**API Endpoints:**
- `GET /api/v1/feature-flags` - List all (admin)
- `POST /api/v1/feature-flags` - Create (admin)
- `PATCH /api/v1/feature-flags/{key}` - Update (admin)
- `DELETE /api/v1/feature-flags/{key}` - Delete (admin)
- `POST /api/v1/feature-flags/evaluate` - Evaluate for context
- `GET /api/v1/feature-flags/evaluate/{key}` - Evaluate current user
- `POST /api/v1/feature-flags/bulk-evaluate` - Bulk evaluation

**Frontend Integration:**
```typescript
// Hook usage
const { enabled } = useFeatureFlag('new-dashboard-ui');

// Component gating
<WithFeatureFlag flagKey="ai-risk-scoring" fallback={<OldComponent />}>
  <NewAIComponent />
</WithFeatureFlag>
```

### 6. API Versioning (`backend/middleware/api_version.py`)

**Version Strategy:**
- URL-based: `/api/v1/`, `/api/v2/`
- Header fallback: `X-API-Version`, `Accept: application/vnd.riskuw.v2+json`
- Legacy support: `/api/` (routes to v2)

**Deprecation Headers:**
```http
Deprecation: true
Sunset: Sat, 31 Dec 2026 23:59:59 GMT
Link: <https://api.example.com/api/v2/...>; rel="successor-version"
Warning: 299 - "API version v1 deprecated..."
X-API-Version: v1
X-API-Supported-Versions: v1, v2
```

**Policy:**
- 12-month deprecation window
- Major versions released annually
- Backward compatibility within major version
- RFC 7807 Problem Details for errors (v2+)

## Data Flow

### Request Flow (v2 API)

```
Client Request
     │
     ▼
┌─────────────┐
│  Nginx      │  TLS termination, rate limiting
│  Ingress    │
└─────────────┘
     │
     ▼
┌─────────────┐
│  API Version│  Extract version from path/header
│  Middleware │  Add deprecation headers if needed
└─────────────┘
     │
     ▼
┌─────────────┐
│  Request ID │  Generate correlation ID
│  Middleware │
└─────────────┘
     │
     ▼
┌─────────────┐
│  Rate Limit │  Per-subject sliding window
│  Middleware │  Per-tenant daily quota
└─────────────┘
     │
     ▼
┌─────────────┐
│  Tenant     │  Extract tenant_id from JWT
│  Context    │  Set PostgreSQL session vars (RLS)
└─────────────┘
     │
     ▼
┌─────────────┐
│  FastAPI    │  Route to versioned router
│  Router     │  (/api/v2/...)
└─────────────┘
     │
     ▼
┌─────────────┐
│  Service    │  Business logic with feature flags
│  Layer      │
└─────────────┘
     │
     ▼
┌─────────────┐
│  Database   │  PostgreSQL with RLS
│  (Postgres) │
└─────────────┘
```

### CI/CD Flow

```
Git Push (main) / Tag (v*)
     │
     ▼
┌─────────────────────────────┐
│  GitHub Actions: CI         │
│  - Lint, Typecheck          │
│  - Unit Tests               │
│  - Integration Tests        │
│  - Build Docker Images      │
│  - Trivy Scan (fs + image)  │
│  - Syft SBOM Generation     │
│  - Cosign Sign + Attest     │
└─────────────────────────────┘
     │
     ▼ (on tag or manual dispatch)
┌─────────────────────────────┐
│  GitHub Actions: CD         │
│  - Deploy to Staging        │
│    (ArgoCD sync)            │
│  - Canary Analysis          │
│    (Argo Rollouts)          │
│  - Manual Approval (Prod)   │
│  - Promote to Production    │
└─────────────────────────────┘
```

## Security Considerations

### Network Security
- **VPC Isolation**: Separate subnets for public, private, database, monitoring
- **NetworkPolicies**: Default deny, explicit allow between services
- **Private Endpoints**: Database/Redis not exposed to internet
- **WAF**: Cloudflare WAF on ingress

### Secrets Management
- **No Secrets in Git**: All secrets via External Secrets Operator
- **Vault Integration**: HashiCorp Vault for dynamic secrets
- **Rotation**: Automatic rotation for database credentials
- **Audit**: All secret access logged

### Image Security
- **Base Images**: Minimal (Alpine/Distroless)
- **Scanning**: Trivy + Grype on every build
- **Signing**: Cosign keyless signing with GitHub OIDC
- **SBOM**: Full transitive dependency bills of materials

### Runtime Security
- **Non-Root Containers**: All pods run as UID 1000
- **Read-Only Filesystems**: Where possible
- **Capability Dropping**: Minimal Linux capabilities
- **Seccomp/AppArmor**: Default profiles

## Observability

### Metrics (Prometheus)
- **RED Metrics**: Rate, Errors, Duration per endpoint
- **USE Metrics**: Utilization, Saturation, Errors per resource
- **Business Metrics**: Submissions, quotes, policies, claims
- **Custom Metrics**: Feature flag evaluations, cache hit rates

### Logging (Structured JSON)
- **Correlation IDs**: Request ID propagated through all services
- **Structured Fields**: tenant_id, user_id, version, feature_flags
- **Log Levels**: DEBUG, INFO, WARN, ERROR with sampling
- **Aggregation**: Loki/Grafana for log querying

### Tracing (OpenTelemetry)
- **Distributed Traces**: End-to-end request tracking
- **Span Attributes**: Version, tenant, feature flags, DB queries
- **Exporters**: OTLP to Tempo/Jaeger

### Alerting
- **SLO-Based**: Error budget burn rate alerts
- **Infrastructure**: Disk, CPU, memory, network
- **Business**: Submission volume drops, quote conversion
- **Security**: Failed auth, rate limit exceeded, WAF blocks

## Disaster Recovery

### Backup Strategy
- **Database**: Daily automated backups to S3 (7/14/30 day retention)
- **Redis**: RDB snapshots + AOF
- **Vault**: Automated unseal keys + seal migration
- **Terraform State**: Versioned in S3 with DynamoDB locking

### Recovery Procedures
1. **RTO**: 4 hours (staging), 2 hours (production)
2. **RPO**: 24 hours (daily backups)
3. **Failover**: Manual with runbook, automated for stateless services
4. **Testing**: Monthly restore drills (documented in runbooks)

## Cost Optimization

### Resource Rightsizing
- **Dev**: K3s single-node, self-hosted DB, 7-day retention
- **Staging**: Managed services, smaller instances, 14-day retention
- **Production**: HA managed services, appropriate sizing, 30-day retention

### Autoscaling
- **HPA**: CPU-based (70% target) for backend/worker/frontend
- **Cluster Autoscaler**: Node pool scaling based on pod demands
- **CronJobs**: Scheduled scaling for batch workloads

## Future Considerations

### Planned Enhancements
1. **Service Mesh**: Istio/Linkerd for mTLS, traffic management
2. **Multi-Region**: Active-passive DR across Hetzner locations
3. **Advanced GitOps**: Progressive delivery with Flagger
4. **Policy Engine**: OPA/Gatekeeper for admission control
5. **Cost Monitoring**: Kubecost integration for showback/chargeback

### Technical Debt
1. **PostgreSQL HA**: Migrate to Patroni/CloudNativePG for HA
2. **Redis Cluster**: Move from single-instance to Redis Cluster
3. **Vault HA**: Multi-node Vault with Raft storage
4. **Image Optimization**: Distroless bases, multi-stage builds

## References

- [Helm Chart Documentation](../deployment/kubernetes.md)
- [Terraform Workflow](../deployment/terraform.md)
- [GitOps Process](../deployment/gitops.md)
- [Operational Runbooks](../operations/runbooks.md)
- [API Versioning Policy](../api/versioning.md)