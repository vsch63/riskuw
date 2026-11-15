# RiskUW GitOps Deployment Guide

## Overview

This guide covers the GitOps continuous deployment process for RiskUW using ArgoCD and Argo Rollouts. The deployment follows a progressive delivery model with canary analysis and manual approval gates.

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   GitHub    │────▶│   ArgoCD    │────▶│ Kubernetes  │
│  (Source)   │     │  (GitOps)   │     │  (Target)   │
└─────────────┘     └─────────────┘     └─────────────┘
       │                   │                   │
       ▼                   ▼                   ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│ GitHub      │     │ Argo        │     │ Argo        │
│ Actions     │     │ Rollouts    │     │ Rollouts    │
│ (CI/CD)     │     │ (Canary)    │     │ (Analysis)  │
└─────────────┘     └─────────────┘     └─────────────┘
```

## ArgoCD Project Structure

### AppProject (`argocd/projects/riskuw.yaml`)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: riskuw
  namespace: argocd
spec:
  description: RiskUW Platform
  sourceRepos:
    - 'https://github.com/org/riskuw'
  destinations:
    - namespace: riskuw
      server: https://kubernetes.default.svc
      name: dev
    - namespace: riskuw
      server: https://kubernetes.default.svc
      name: staging
    - namespace: riskuw
      server: https://kubernetes.default.svc
      name: prod
  clusterResourceWhitelist:
    - group: ''
      kind: Namespace
  namespaceResourceBlacklist:
    - group: ''
      kind: ResourceQuota
    - group: ''
      kind: LimitRange
  roles:
    - name: admin
      description: Full access
      policies:
        - p, proj:riskuw:admin, applications, *, riskuw/*, allow
      groups:
        - platform-admins
    - name: viewer
      description: Read-only access
      policies:
        - p, proj:riskuw:viewer, applications, get, riskuw/*, allow
      groups:
        - developers
```

### Applications

#### Development (`argocd/applications/riskuw-dev.yaml`)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: riskuw-dev
  namespace: argocd
  finalizers:
    - resources-finalizer.argocd.argoproj.io
spec:
  project: riskuw
  source:
    repoURL: https://github.com/org/riskuw
    targetRevision: main
    path: helm/riskuw
    helm:
      valueFiles:
        - values-dev.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: riskuw
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
      allowEmpty: false
    syncOptions:
      - CreateNamespace=true
      - PrunePropagationPolicy=foreground
      - PruneLast=true
  revisionHistoryLimit: 10
```

#### Staging (`argocd/applications/riskuw-staging.yaml`)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: riskuw-staging
  namespace: argocd
  finalizers:
    - resources-finalizer.argocd.argoproj.io
spec:
  project: riskuw
  source:
    repoURL: https://github.com/org/riskuw
    targetRevision: main
    path: helm/riskuw
    helm:
      valueFiles:
        - values-staging.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: riskuw
  syncPolicy:
    automated:
      prune: true
      selfHeal: false
    syncOptions:
      - CreateNamespace=true
      - PrunePropagationPolicy=foreground
  revisionHistoryLimit: 20
```

#### Production (`argocd/applications/riskuw-prod.yaml`)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: riskuw-prod
  namespace: argocd
  finalizers:
    - resources-finalizer.argocd.argoproj.io
spec:
  project: riskuw
  source:
    repoURL: https://github.com/org/riskuw
    targetRevision: main
    path: helm/riskuw
    helm:
      valueFiles:
        - values-prod.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: riskuw
  syncPolicy:
    automated:
      prune: false
      selfHeal: false
    syncOptions:
      - CreateNamespace=true
  revisionHistoryLimit: 30
```

#### Rollout Application (`argocd/applications/rollout-backend.yaml`)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: rollout-backend
  namespace: argocd
spec:
  project: riskuw
  source:
    repoURL: https://github.com/org/riskuw
    targetRevision: main
    path: helm/riskuw
    helm:
      valueFiles:
        - values-prod.yaml
      parameters:
        - name: backend.strategy
          value: Canary
  destination:
    server: https://kubernetes.default.svc
    namespace: riskuw
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

## Canary Deployment Strategy

### Staging Canary (Fast)

```yaml
# In values-staging.yaml
backend:
  strategy: Canary
  canary:
    steps:
      - setWeight: 10
      - pause: {duration: 5m}
      - setWeight: 30
      - pause: {duration: 5m}
      - setWeight: 50
      - pause: {duration: 5m}
      - setWeight: 70
      - pause: {duration: 5m}
      - setWeight: 90
      - pause: {duration: 5m}
      - setWeight: 100
    analysis:
      templates:
        - templateName: success-rate
      args:
        - name: service-name
          value: riskuw-backend
      startingStep: 1
```

### Production Canary (Slow)

```yaml
# In values-prod.yaml
backend:
  strategy: Canary
  canary:
    steps:
      - setWeight: 5
      - pause: {duration: 10m}
      - setWeight: 15
      - pause: {duration: 15m}
      - setWeight: 30
      - pause: {duration: 20m}
      - setWeight: 50
      - pause: {duration: 30m}
      - setWeight: 70
      - pause: {duration: 30m}
      - setWeight: 90
      - pause: {duration: 20m}
      - setWeight: 100
    analysis:
      templates:
        - templateName: success-rate
        - templateName: latency-p95
        - templateName: error-budget
      args:
        - name: service-name
          value: riskuw-backend
      startingStep: 1
```

### Analysis Templates

```yaml
# argocd/analysis-templates/success-rate.yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: success-rate
  namespace: argocd
spec:
  args:
    - name: service-name
  metrics:
    - name: success-rate
      interval: 1m
      successCondition: result[0] >= 0.99
      failureLimit: 3
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc:9090
          query: |
            sum(rate(http_requests_total{job="{{args.service-name}}",status=~"2.."}[5m]))
            /
            sum(rate(http_requests_total{job="{{args.service-name}}"}[5m]))
```

```yaml
# argocd/analysis-templates/latency-p95.yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: latency-p95
  namespace: argocd
spec:
  args:
    - name: service-name
  metrics:
    - name: latency-p95
      interval: 2m
      successCondition: result[0] <= 2
      failureLimit: 2
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc:9090
          query: |
            histogram_quantile(0.95,
              sum(rate(http_request_duration_seconds_bucket{job="{{args.service-name}}"}[5m]))
              by (le)
            )
```

```yaml
# argocd/analysis-templates/error-budget.yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: error-budget
  namespace: argocd
spec:
  args:
    - name: service-name
  metrics:
    - name: error-budget
      interval: 5m
      successCondition: result[0] <= 0.01
      failureLimit: 1
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc:9090
          query: |
            sum(rate(http_requests_total{job="{{args.service-name}}",status=~"5.."}[5m]))
            /
            sum(rate(http_requests_total{job="{{args.service-name}}"}[5m]))
```

## CD Pipeline (`.github/workflows/cd.yml`)

### Workflow Triggers

```yaml
on:
  push:
    tags:
      - 'v*'
  workflow_dispatch:
    inputs:
      environment:
        description: 'Target environment'
        required: true
        type: choice
        options:
          - staging
          - production
      version:
        description: 'Version to deploy (tag or commit SHA)'
        required: false
```

### Pipeline Stages

```yaml
jobs:
  build-and-scan:
    name: Build & Security Scan
    runs-on: ubuntu-latest
    outputs:
      image-tag: ${{ steps.build.outputs.image-tag }}
    steps:
      - uses: actions/checkout@v4
      - name: Build Docker images
        id: build
        run: |
          TAG=${{ github.ref_name || github.sha }}
          docker build -t ghcr.io/org/riskuw/backend:$TAG ./backend
          docker build -t ghcr.io/org/riskuw/frontend:$TAG ./frontend
          docker build -t ghcr.io/org/riskuw/worker:$TAG ./backend -f Dockerfile.worker
          echo "image-tag=$TAG" >> $GITHUB_OUTPUT
      - name: Push images
        run: |
          echo ${{ secrets.GHCR_TOKEN }} | docker login ghcr.io -u ${{ github.actor }} --password-stdin
          docker push ghcr.io/org/riskuw/backend:${{ steps.build.outputs.image-tag }}
          docker push ghcr.io/org/riskuw/frontend:${{ steps.build.outputs.image-tag }}
          docker push ghcr.io/org/riskuw/worker:${{ steps.build.outputs.image-tag }}

  deploy-staging:
    name: Deploy to Staging
    needs: build-and-scan
    if: github.event_name == 'push' || inputs.environment == 'staging'
    runs-on: ubuntu-latest
    environment: staging
    steps:
      - uses: actions/checkout@v4
      - name: Update Helm values with new image tag
        run: |
          TAG=${{ needs.build-and-scan.outputs.image-tag }}
          sed -i "s/tag: .*/tag: $TAG/" helm/riskuw/values-staging.yaml
      - name: Commit and push values update
        run: |
          git config user.name "github-actions"
          git config user.email "actions@github.com"
          git add helm/riskuw/values-staging.yaml
          git commit -m "chore: update staging image to ${{ needs.build-and-scan.outputs.image-tag }}"
          git push
      - name: Wait for ArgoCD sync
        run: |
          argocd app wait riskuw-staging --health --timeout 300

  canary-analysis-staging:
    name: Canary Analysis (Staging)
    needs: deploy-staging
    runs-on: ubuntu-latest
    steps:
      - name: Monitor Argo Rollout
        run: |
          argocd app get rollout-backend-staging --refresh
          argocd app wait rollout-backend-staging --health --timeout 600

  deploy-production:
    name: Deploy to Production
    needs: canary-analysis-staging
    if: github.event_name == 'workflow_dispatch' && inputs.environment == 'production'
    runs-on: ubuntu-latest
    environment: production
    steps:
      - uses: actions/checkout@v4
      - name: Update production values
        run: |
          TAG=${{ needs.build-and-scan.outputs.image-tag }}
          sed -i "s/tag: .*/tag: $TAG/" helm/riskuw/values-prod.yaml
      - name: Commit and push
        run: |
          git config user.name "github-actions"
          git config user.email "actions@github.com"
          git add helm/riskuw/values-prod.yaml
          git commit -m "chore: update production image to ${{ needs.build-and-scan.outputs.image-tag }}"
          git push

  approval-gate:
    name: Manual Approval
    needs: deploy-production
    runs-on: ubuntu-latest
    environment: production-approval
    steps:
      - name: Wait for approval
        uses: trstringer/manual-approval@v1
        with:
          secret: ${{ github.token }}
          approvers: platform-leads
          minimum-approvals: 1
          issue-title: "Production Deployment Approval"
          issue-body: "Deploy ${{ needs.build-and-scan.outputs.image-tag }} to production?"

  promote-production:
    name: Promote to Production
    needs: approval-gate
    runs-on: ubuntu-latest
    steps:
      - name: Trigger ArgoCD sync
        run: |
          argocd app sync riskuw-prod --prune
      - name: Monitor production canary
        run: |
          argocd app wait rollout-backend-prod --health --timeout 1800
      - name: Verify health
        run: |
          ./scripts/cd/verify-health.sh production
```

## Promotion Script (`scripts/cd/promote.sh`)

```bash
#!/bin/bash
set -euo pipefail

# Usage: ./promote.sh <environment> <version>
# Environments: staging, production

ENVIRONMENT="${1:-staging}"
VERSION="${2:-latest}"

echo "🚀 Promoting RiskUW to $ENVIRONMENT (version: $VERSION)"

# Update Helm values
VALUES_FILE="helm/riskuw/values-${ENVIRONMENT}.yaml"
sed -i "s/tag: .*/tag: $VERSION/" "$VALUES_FILE"

# Commit and push
git config user.name "ci-bot"
git config user.email "ci-bot@riskuw.example.com"
git add "$VALUES_FILE"
git commit -m "chore: update $ENVIRONMENT image to $VERSION"
git push origin main

# Wait for ArgoCD to detect change
echo "⏳ Waiting for ArgoCD to detect changes..."
sleep 10

# Trigger sync
if [[ "$ENVIRONMENT" == "production" ]]; then
    echo "🔄 Syncing production (manual approval required)..."
    argocd app sync riskuw-prod --prune
else
    echo "🔄 Syncing staging..."
    argocd app sync riskuw-staging --prune
fi

# Monitor rollout
ROLLAPP="rollout-backend-${ENVIRONMENT}"
echo "📊 Monitoring rollout: $ROLLAPP"
argocd app wait "$ROLLAPP" --health --timeout 1800

# Verify deployment
./scripts/cd/verify-health.sh "$ENVIRONMENT"

echo "✅ Promotion to $ENVIRONMENT completed successfully!"
```

## Health Verification (`scripts/cd/verify-health.sh`)

```bash
#!/bin/bash
set -euo pipefail

ENVIRONMENT="${1:-staging}"
NAMESPACE="riskuw"

echo "🔍 Verifying health for $ENVIRONMENT..."

# Check pod status
echo "📦 Pod status:"
kubectl get pods -n "$NAMESPACE" -l app.kubernetes.io/instance=riskuw

# Check services
echo "🔗 Services:"
kubectl get svc -n "$NAMESPACE" -l app.kubernetes.io/instance=riskuw

# Check ingress
echo "🌐 Ingress:"
kubectl get ingress -n "$NAMESPACE"

# Check HPA
echo "📈 HPA status:"
kubectl get hpa -n "$NAMESPACE"

# Health endpoint checks
BACKEND_URL="https://api-${ENVIRONMENT}.riskuw.example.com/health"
FRONTEND_URL="https://${ENVIRONMENT}.riskuw.example.com/"

echo "🏥 Checking health endpoints..."
curl -sf "$BACKEND_URL" | jq '.status'
curl -sf "$FRONTEND_URL" > /dev/null && echo "Frontend: OK" || echo "Frontend: FAILED"

# Check rollout status (if applicable)
if kubectl get rollout riskuw-backend -n "$NAMESPACE" >/dev/null 2>&1; then
    echo "🚀 Rollout status:"
    kubectl argo rollouts get rollout riskuw-backend -n "$NAMESPACE"
fi

echo "✅ Health verification complete"
```

## Manual Operations

### Sync Application

```bash
# Sync specific app
argocd app sync riskuw-staging

# Sync with prune
argocd app sync riskuw-staging --prune

# Dry run
argocd app sync riskuw-staging --dry-run
```

### Rollback

```bash
# View history
argocd app history riskuw-prod

# Rollback to specific revision
argocd app rollback riskuw-prod 5

# Rollback rollout
kubectl argo rollouts abort rollout/riskuw-backend -n riskuw
kubectl argo rollouts undo rollout/riskuw-backend -n riskuw
```

### Pause/Resume Rollout

```bash
# Pause
kubectl argo rollouts pause rollout/riskuw-backend -n riskuw

# Resume
kubectl argo rollouts promote rollout/riskuw-backend -n riskuw
```

### View Canary Analysis

```bash
# Get analysis runs
kubectl get analysisrun -n riskuw

# View analysis details
kubectl describe analysisrun <name> -n riskuw

# View metrics
kubectl get analysistemplate -n argocd
```

## Troubleshooting

### Common Issues

#### Application Out of Sync

```bash
# Check diff
argocd app diff riskuw-staging

# Force sync
argocd app sync riskuw-staging --force
```

#### Rollout Stuck

```bash
# Check rollout status
kubectl argo rollouts get rollout riskuw-backend -n riskuw

# Check analysis runs
kubectl get analysisrun -n riskuw -w

# Abort and retry
kubectl argo rollouts abort rollout/riskuw-backend -n riskuw
argocd app sync rollout-backend-staging
```

#### ImagePullBackOff

```bash
# Verify image exists
docker pull ghcr.io/org/riskuw/backend:TAG

# Check secret
kubectl get secret ghcr-secret -n riskuw

# Recreate secret
kubectl create secret docker-registry ghcr-secret \
  --docker-server=ghcr.io \
  --docker-username=USERNAME \
  --docker-password=TOKEN \
  -n riskuw --dry-run=client -o yaml | kubectl apply -f -
```

### Debug Commands

```bash
# ArgoCD app logs
argocd app logs riskuw-staging --container backend

# Rollout controller logs
kubectl logs -n argocd -l app.kubernetes.io/name=argo-rollouts

# ArgoCD server logs
kubectl logs -n argocd -l app.kubernetes.io/name=argocd-server
```

## Best Practices

1. **Always use tags for releases** - Never deploy `latest`
2. **Test in staging first** - Full canary analysis before production
3. **Monitor during rollout** - Watch metrics in Grafana
4. **Keep rollback ready** - Know the previous stable version
5. **Document changes** - Update CHANGELOG.md with each release
6. **Automate verification** - Use `verify-health.sh` in pipeline
7. **Limit concurrent changes** - One deployment at a time per environment

## References

- [ArgoCD Documentation](https://argo-cd.readthedocs.io/)
- [Argo Rollouts Documentation](https://argo-rollouts.readthedocs.io/)
- [Helm Chart Documentation](../deployment/kubernetes.md)
- [Terraform Workflow](../deployment/terraform.md)
- [Operational Runbooks](../operations/runbooks.md)