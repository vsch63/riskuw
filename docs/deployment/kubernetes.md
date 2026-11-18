# RiskUW Kubernetes Deployment Guide

## Overview

This guide covers deploying the RiskUW platform to Kubernetes using Helm charts. The platform is designed to run on Hetzner Cloud (K3s or managed Kubernetes) but is compatible with any CNCF-certified Kubernetes cluster.

## Prerequisites

- Kubernetes 1.27+
- Helm 3.12+
- kubectl configured for target cluster
- Container registry access (GHCR)
- Ingress controller (NGINX)
- Cert-manager (for TLS)
- Prometheus Operator (for ServiceMonitors)

## Quick Start

### 1. Add Helm Repository (if published)

```bash
helm repo add riskuw https://charts.riskuw.example.com
helm repo update
```

### 2. Install from Local Chart

```bash
cd helm/riskuw
helm upgrade --install riskuw . \
  --namespace riskuw \
  --create-namespace \
  -f values-prod.yaml
```

### 3. Verify Deployment

```bash
# Check pod status
kubectl get pods -n riskuw

# Check services
kubectl get svc -n riskuw

# Check ingress
kubectl get ingress -n riskuw

# Check HPA
kubectl get hpa -n riskuw
```

## Environment Configurations

### Development (`values-dev.yaml`)

```yaml
global:
  environment: "development"
  imageRegistry: "ghcr.io"
  imagePullSecrets: ["ghcr-secret"]

backend:
  replicaCount: 1
  resources:
    limits: { cpu: "500m", memory: "512Mi" }
    requests: { cpu: "100m", memory: "128Mi" }
  autoscaling:
    enabled: false

frontend:
  replicaCount: 1

worker:
  replicaCount: 1

postgres:
  persistence:
    size: "10Gi"
  resources:
    limits: { cpu: "1000m", memory: "2Gi" }

redis:
  persistence:
    size: "2Gi"

vault:
  persistence:
    size: "2Gi"

ingress:
  className: "nginx"
  hosts:
    - host: "dev.riskuw.example.com"
      paths:
        - path: "/"
          service: frontend
        - path: "/api"
          service: backend

networkPolicies:
  enabled: false  # Disabled for easier debugging
```

### Staging (`values-staging.yaml`)

```yaml
global:
  environment: "staging"

backend:
  replicaCount: 2
  autoscaling:
    enabled: true
    minReplicas: 2
    maxReplicas: 5

frontend:
  replicaCount: 2

worker:
  replicaCount: 2

postgres:
  persistence:
    size: "50Gi"

ingress:
  hosts:
    - host: "staging.riskuw.example.com"

networkPolicies:
  enabled: true
```

### Production (`values-prod.yaml`)

```yaml
global:
  environment: "production"

backend:
  replicaCount: 3
  resources:
    limits: { cpu: "1000m", memory: "1Gi" }
    requests: { cpu: "250m", memory: "512Mi" }
  autoscaling:
    enabled: true
    minReplicas: 3
    maxReplicas: 10
    targetCPUUtilization: 70

frontend:
  replicaCount: 3

worker:
  replicaCount: 3

postgres:
  persistence:
    size: "200Gi"
  resources:
    limits: { cpu: "2000m", memory: "4Gi" }

redis:
  persistence:
    size: "20Gi"

vault:
  persistence:
    size: "20Gi"

ingress:
  className: "nginx"
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
    nginx.ingress.kubernetes.io/proxy-body-size: "50m"
    nginx.ingress.kubernetes.io/rate-limit: "100"
  hosts:
    - host: "riskuw.example.com"
      paths:
        - path: "/"
          service: frontend
        - path: "/api"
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

## Configuration

### Required Secrets

Create the following secrets before deployment:

```bash
# Database
kubectl create secret generic riskuw-secrets \
  --namespace riskuw \
  --from-literal=DATABASE_URL="postgresql://user:pass@postgres:5432/uw_platform" \
  --from-literal=REDIS_URL="redis://:pass@redis:6379/0" \
  --from-literal=JWT_SECRET="your-jwt-secret" \
  --from-literal=VAULT_TOKEN="your-vault-token" \
  --from-literal=SENTRY_DSN="your-sentry-dsn"

# External Secrets (recommended)
# See: https://external-secrets.io/
```

### ConfigMap Values

Key configuration options in `values.yaml`:

| Parameter | Description | Default |
|-----------|-------------|---------|
| `global.imageRegistry` | Container registry | `ghcr.io` |
| `global.domain` | Base domain | `riskuw.example.com` |
| `backend.replicaCount` | Backend replicas | `3` |
| `backend.autoscaling.enabled` | Enable HPA | `true` |
| `postgres.persistence.size` | PG volume size | `50Gi` |
| `redis.persistence.size` | Redis volume size | `10Gi` |
| `ingress.className` | Ingress class | `nginx` |
| `networkPolicies.enabled` | Enable NetworkPolicies | `true` |

### Image Tags

Update image tags for deployments:

```bash
# Via Helm values
helm upgrade riskuw . \
  --set backend.tag=v1.2.3 \
  --set frontend.tag=v1.2.3 \
  --set worker.tag=v1.2.3

# Or edit values file
sed -i 's/tag: .*/tag: v1.2.3/' values-prod.yaml
helm upgrade riskuw . -f values-prod.yaml
```

## Ingress Configuration

### NGINX Ingress Annotations

```yaml
ingress:
  annotations:
    # TLS
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
    
    # Rate limiting
    nginx.ingress.kubernetes.io/rate-limit: "100"
    nginx.ingress.kubernetes.io/rate-limit-window: "1s"
    
    # Body size
    nginx.ingress.kubernetes.io/proxy-body-size: "50m"
    
    # Timeouts
    nginx.ingress.kubernetes.io/proxy-connect-timeout: "30"
    nginx.ingress.kubernetes.io/proxy-read-timeout: "60"
    nginx.ingress.kubernetes.io/proxy-send-timeout: "60"
    
    # Security
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
    nginx.ingress.kubernetes.io/force-ssl-redirect: "true"
```

### Path Routing

| Path | Service | Description |
|------|---------|-------------|
| `/` | frontend | React SPA |
| `/api` | backend | FastAPI backend |
| `/api/v1` | backend | API v1 (legacy) |
| `/api/v2` | backend | API v2 (current) |
| `/health` | backend | Health check |

## Monitoring

### ServiceMonitors

The chart creates ServiceMonitors for Prometheus scraping:

```yaml
# Backend metrics
- job_name: 'riskuw-backend'
  metrics_path: /metrics
  kubernetes_sd_configs:
    - role: pod
      namespaces:
        names: [riskuw]
  relabel_configs:
    - source_labels: [__meta_kubernetes_pod_label_component]
      action: keep
      regex: backend

# Frontend metrics (if exposed)
- job_name: 'riskuw-frontend'
```

### Key Metrics to Monitor

| Metric | Description | Alert Threshold |
|--------|-------------|-----------------|
| `http_requests_total` | Request rate by endpoint | - |
| `http_request_duration_seconds` | Latency histogram | p99 > 5s |
| `http_requests_total{status=~"5.."}` | 5xx error rate | > 1% |
| `process_resident_memory_bytes` | Memory usage | > 80% limit |
| `container_cpu_usage_seconds_total` | CPU usage | > 80% limit |
| `kube_pod_status_phase` | Pod health | Pending > 5m |

### Grafana Dashboards

Import the provided dashboard (`grafana/dashboards/riskuw-overview.json`) or create custom dashboards for:

- API Overview (request rate, latency, errors)
- Business Metrics (submissions, quotes, policies)
- Infrastructure (CPU, memory, disk, network)
- Feature Flags (evaluation rates, rollout status)

## Scaling

### Horizontal Pod Autoscaler (HPA)

```yaml
# Backend HPA (created by chart)
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: riskuw-backend
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: riskuw-backend
  minReplicas: 3
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
        - type: Percent
          value: 10
          periodSeconds: 60
    scaleUp:
      stabilizationWindowSeconds: 0
      policies:
        - type: Percent
          value: 100
          periodSeconds: 15
        - type: Pods
          value: 4
          periodSeconds: 15
      selectPolicy: Max
```

### Manual Scaling

```bash
# Scale backend
kubectl scale deployment riskuw-backend --replicas=5 -n riskuw

# Scale worker
kubectl scale deployment riskuw-worker --replicas=3 -n riskuw

# Disable HPA temporarily
kubectl patch hpa riskuw-backend -n riskuw -p '{"spec":{"minReplicas":5,"maxReplicas":5}}'
```

## Troubleshooting

### Common Issues

#### Pods Stuck in Pending

```bash
# Check events
kubectl describe pod <pod-name> -n riskuw

# Common causes:
# - Insufficient resources (check node capacity)
# - PVC not bound (check storage class)
# - Image pull error (check imagePullSecrets)
```

#### ImagePullBackOff

```bash
# Verify secret exists
kubectl get secret ghcr-secret -n riskuw

# Create if missing
kubectl create secret docker-registry ghcr-secret \
  --docker-server=ghcr.io \
  --docker-username=USERNAME \
  --docker-password=TOKEN \
  -n riskuw
```

#### Database Connection Errors

```bash
# Check PostgreSQL pod
kubectl logs -l component=postgres -n riskuw

# Verify service
kubectl get svc riskuw-postgres -n riskuw

# Test connection
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  pg_isready -h riskuw-postgres -p 5432
```

#### Ingress 502/503

```bash
# Check ingress controller logs
kubectl logs -n ingress-nginx -l app.kubernetes.io/component=controller

# Check backend service
kubectl get endpoints riskuw-backend -n riskuw

# Verify NetworkPolicy
kubectl get networkpolicy -n riskuw
```

### Debugging Commands

```bash
# Port forward for local access
kubectl port-forward svc/riskuw-backend 8000:8000 -n riskuw

# Execute into pod
kubectl exec -it deployment/riskuw-backend -n riskuw -- bash

# View logs with timestamps
kubectl logs -f deployment/riskuw-backend -n riskuw --timestamps

# Check resource usage
kubectl top pods -n riskuw
kubectl top nodes
```

## Upgrades

### Helm Upgrade

```bash
# Dry run first
helm upgrade riskuw . -f values-prod.yaml --dry-run --debug

# Upgrade
helm upgrade riskuw . -f values-prod.yaml

# Rollback if needed
helm rollback riskuw 1 -n riskuw
```

### Blue-Green Deployment (via ArgoCD)

```bash
# ArgoCD handles this automatically
# For manual: create new release, switch ingress
```

### Database Migrations

Migrations run automatically on backend startup via lifespan handler. For manual control:

```bash
# Run migrations manually
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic upgrade head

# Check migration status
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic current
```

## Security Hardening

### Pod Security Standards

The chart uses restricted PSS profile:

```yaml
# Enforced via Pod Security Admission
securityContext:
  runAsNonRoot: true
  runAsUser: 1000
  fsGroup: 1000
  seccompProfile:
    type: RuntimeDefault
  capabilities:
    drop: ["ALL"]
```

### Network Policies

Default deny with explicit allows:

```yaml
# Backend can talk to postgres, redis, vault
# Frontend can talk to backend
# Worker can talk to backend, postgres, redis
# Monitoring can scrape metrics
# No cross-namespace traffic by default
```

### Image Verification

Enable signature verification:

```yaml
# In values.yaml
imagePullPolicy: Always
# Use cosign verification in admission controller
```

## Backup & Restore

### Velero (Recommended)

```bash
# Install Velero
velero install \
  --provider aws \
  --plugins velero/velero-plugin-for-aws:v1.8.0 \
  --bucket riskuw-backups \
  --secret-file ./credentials-velero \
  --backup-location-config region=eu-central-1

# Schedule daily backups
velero schedule create riskuw-daily \
  --schedule "0 2 * * *" \
  --include-namespaces riskuw \
  --ttl 720h
```

### Manual Backup

```bash
# Backup PostgreSQL
kubectl exec -it postgresql-0 -n riskuw -- \
  pg_dump -U postgres uw_platform | gzip > backup-$(date +%Y%m%d).sql.gz

# Backup Redis
kubectl exec -it redis-0 -n riskuw -- \
  redis-cli --rdb - > redis-backup-$(date +%Y%m%d).rdb
```

## Maintenance Windows

### Planned Maintenance

1. **Weekly**: Sunday 04:00-06:00 UTC (cluster updates)
2. **Monthly**: First Saturday 02:00-04:00 UTC (OS patches)
3. **Quarterly**: Major version upgrades

### Emergency Maintenance

- Security patches: Within 24 hours of CVE disclosure
- Critical bugs: As needed with stakeholder communication

## Rollback Procedures

### Helm Rollback

```bash
# List releases
helm history riskuw -n riskuw

# Rollback to previous
helm rollback riskuw -n riskuw

# Rollback to specific revision
helm rollback riskuw 5 -n riskuw
```

### ArgoCD Rollback

```bash
# Via CLI
argocd app rollback riskuw-prod 5

# Via UI: Applications > riskuw-prod > History > Rollback
```

### Database Rollback

```bash
# Restore from backup
gunzip -c backup-20240115.sql.gz | kubectl exec -i postgresql-0 -n riskuw -- \
  psql -U postgres -d uw_platform

# Or use Alembic downgrade (if reversible)
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic downgrade -1
```