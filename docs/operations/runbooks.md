# RiskUW Operational Runbooks

## Overview

This document contains operational runbooks for common scenarios including scaling, rollback, disaster recovery, and incident response.

---

## Runbook: Horizontal Scaling

### Scenario
Need to scale backend/worker/frontend pods due to increased load.

### Prerequisites
- `kubectl` access to cluster
- HPA configured (enabled by default in staging/prod)

### Manual Scaling (Immediate)

```bash
# Scale backend
kubectl scale deployment riskuw-backend --replicas=10 -n riskuw

# Scale worker
kubectl scale deployment riskuw-worker --replicas=5 -n riskuw

# Scale frontend
kubectl scale deployment riskuw-frontend --replicas=5 -n riskuw
```

### Disable HPA Temporarily

```bash
# Patch HPA to fixed replicas
kubectl patch hpa riskuw-backend -n riskuw -p '{"spec":{"minReplicas":10,"maxReplicas":10}}'
kubectl patch hpa riskuw-worker -n riskuw -p '{"spec":{"minReplicas":5,"maxReplicas":5}}'
kubectl patch hpa riskuw-frontend -n riskuw -p '{"spec":{"minReplicas":5,"maxReplicas":5}}'
```

### Re-enable HPA

```bash
# Restore original HPA config
kubectl patch hpa riskuw-backend -n riskuw -p '{"spec":{"minReplicas":3,"maxReplicas":10}}'
kubectl patch hpa riskuw-worker -n riskuw -p '{"spec":{"minReplicas":2,"maxReplicas":8}}'
kubectl patch hpa riskuw-frontend -n riskuw -p '{"spec":{"minReplicas":2,"maxReplicas":6}}'
```

### Verify Scaling

```bash
# Watch pod creation
kubectl get pods -n riskuw -w

# Check HPA status
kubectl get hpa -n riskuw

# Check resource usage
kubectl top pods -n riskuw
```

---

## Runbook: Service Rollback

### Scenario
New deployment introduced bugs, need to rollback to previous version.

### Option 1: Helm Rollback (Fastest)

```bash
# List release history
helm history riskuw -n riskuw

# Rollback to previous revision
helm rollback riskuw -n riskuw

# Rollback to specific revision
helm rollback riskuw 5 -n riskuw
```

### Option 2: ArgoCD Rollback

```bash
# View application history
argocd app history riskuw-prod

# Rollback to revision
argocd app rollback riskuw-prod 5
```

### Option 3: Argo Rollouts Rollback

```bash
# Abort current rollout
kubectl argo rollouts abort rollout/riskuw-backend -n riskuw

# Undo to previous stable version
kubectl argo rollouts undo rollout/riskuw-backend -n riskuw

# Check rollout status
kubectl argo rollouts get rollout riskuw-backend -n riskuw
```

### Option 4: Image Tag Rollback (GitOps)

```bash
# Find previous image tag
git log --oneline -20 -- helm/riskuw/values-prod.yaml

# Update values file to previous tag
sed -i 's/tag: v1.2.3/tag: v1.2.2/' helm/riskuw/values-prod.yaml

# Commit and push
git add helm/riskuw/values-prod.yaml
git commit -m "rollback: revert to v1.2.2"
git push

# ArgoCD will auto-sync (dev) or manual sync (staging/prod)
argocd app sync riskuw-prod --prune
```

### Verify Rollback

```bash
# Check pod images
kubectl get pods -n riskuw -o jsonpath='{.items[*].spec.containers[*].image}'

# Health check
curl https://api.riskuw.example.com/health
curl https://riskuw.example.com/
```

---

## Runbook: Disaster Recovery

### Scenario
Complete cluster/region failure, need to restore from backup.

### RTO/RPO Targets

| Environment | RTO | RPO |
|-------------|-----|-----|
| Dev | 4 hours | 24 hours |
| Staging | 2 hours | 24 hours |
| Production | 1 hour | 1 hour |

### Step 1: Provision New Infrastructure

```bash
# Using Terraform (assumes state is intact)
cd terraform/envs/prod
terraform apply -var-file=terraform.tfvars

# Get kubeconfig
terraform output -raw kubeconfig > kubeconfig.yaml
export KUBECONFIG=kubeconfig.yaml
```

### Step 2: Restore Database

```bash
# List available backups
aws s3 ls s3://riskuw-backups/postgres/prod/

# Download latest backup
aws s3 cp s3://riskuw-backups/postgres/prod/backup-20240115.sql.gz .

# Restore to new PostgreSQL
gunzip -c backup-20240115.sql.gz | kubectl exec -i postgresql-0 -n riskuw -- \
  psql -U postgres -d uw_platform

# Verify restore
kubectl exec -it postgresql-0 -n riskuw -- \
  psql -U postgres -d uw_platform -c "SELECT count(*) FROM submissions;"
```

### Step 3: Restore Redis

```bash
# Download Redis backup
aws s3 cp s3://riskuw-backups/redis/prod/redis-backup-20240115.rdb .

# Restore (requires Redis restart)
kubectl cp redis-backup-20240115.rdb riskuw/redis-0:/data/dump.rdb
kubectl exec -it redis-0 -n riskuw -- redis-cli SHUTDOWN NOSAVE
# Redis will restart and load dump.rdb
```

### Step 4: Restore Vault

```bash
# If using Vault Raft, unseal with keys
# Keys stored in 1Password / HashiCorp Vault DR

# Manual unseal (3 of 5 keys needed)
kubectl exec -it vault-0 -n riskuw -- vault operator unseal KEY1
kubectl exec -it vault-0 -n riskuw -- vault operator unseal KEY2
kubectl exec -it vault-0 -n riskuw -- vault operator unseal KEY3
```

### Step 5: Deploy Application

```bash
# Deploy via Helm
cd ../../helm/riskuw
helm upgrade --install riskuw . \
  -f values-prod.yaml \
  --namespace riskuw \
  --create-namespace

# Verify deployment
./scripts/cd/verify-health.sh production
```

### Step 6: Update DNS

```bash
# If LoadBalancer IP changed, update Cloudflare
# Via Terraform
cd terraform/envs/prod
terraform apply -target=module.dns.cloudflare_record.main -var-file=terraform.tfvars

# Or manually in Cloudflare dashboard
```

---

## Runbook: Database Migration Issues

### Scenario
Alembic migration failed or needs manual intervention.

### Check Migration Status

```bash
# Current revision
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic current

# Migration history
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic history --verbose

# Show pending migrations
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic show head
```

### Run Migrations Manually

```bash
# Upgrade to head
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic upgrade head

# Upgrade specific revision
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic upgrade <revision>

# Downgrade (if reversible)
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic downgrade -1
```

### Fix Failed Migration

```bash
# 1. Check error in logs
kubectl logs deployment/riskuw-backend -n riskuw | grep -A 20 "alembic"

# 2. If partial migration, mark as done
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic stamp head

# 3. Or create fix migration
kubectl exec -it deployment/riskuw-backend -n riskuw -- \
  python -m alembic revision -m "fix: description"
# Edit generated file, then upgrade
```

### Emergency: Disable Auto-Migration

```bash
# Set env var to disable auto-migration on startup
kubectl set env deployment/riskuw-backend -n riskuw RUN_MIGRATIONS=false

# After manual fix, re-enable
kubectl set env deployment/riskuw-backend -n riskuw RUN_MIGRATIONS=true
```

---

## Runbook: Certificate Renewal

### Scenario
TLS certificates expiring or expired.

### Check Certificate Status

```bash
# Check cert-manager certificates
kubectl get certificates -n riskuw

# Check certificate details
kubectl describe certificate riskuw-tls -n riskuw

# Check cert-manager logs
kubectl logs -n cert-manager -l app=cert-manager
```

### Force Renewal

```bash
# Delete secret to trigger renewal
kubectl delete secret riskuw-tls -n riskuw

# Or annotate certificate
kubectl annotate certificate riskuw-tls -n riskuw \
  cert-manager.io/force-renewal=$(date +%s) --overwrite
```

### Manual Certificate (Emergency)

```bash
# Generate self-signed for testing
openssl req -x509 -nodes -days 30 -newkey rsa:2048 \
  -keyout tls.key -out tls.crt \
  -subj "/CN=riskuw.example.com" \
  -addext "subjectAltName=DNS:riskuw.example.com,DNS:api.riskuw.example.com"

# Create secret
kubectl create secret tls riskuw-tls \
  --cert=tls.crt --key=tls.key \
  -n riskuw --dry-run=client -o yaml | kubectl apply -f -
```

---

## Runbook: Secrets Rotation

### Scenario
Rotate database passwords, JWT secrets, API keys.

### Database Password Rotation

```bash
# 1. Generate new password
NEW_PASSWORD=$(openssl rand -base64 32)

# 2. Update in PostgreSQL
kubectl exec -it postgresql-0 -n riskuw -- \
  psql -U postgres -c "ALTER USER riskuw WITH PASSWORD '$NEW_PASSWORD';"

# 3. Update Kubernetes secret
kubectl create secret generic riskuw-secrets \
  --namespace riskuw \
  --from-literal=DATABASE_URL="postgresql://riskuw:$NEW_PASSWORD@postgres:5432/uw_platform" \
  --dry-run=client -o yaml | kubectl apply -f -

# 4. Restart backend pods
kubectl rollout restart deployment/riskuw-backend -n riskuw
kubectl rollout restart deployment/riskuw-worker -n riskuw
```

### JWT Secret Rotation

```bash
# 1. Generate new secret
NEW_JWT=$(openssl rand -hex 32)

# 2. Update secret
kubectl create secret generic riskuw-secrets \
  --namespace riskuw \
  --from-literal=JWT_SECRET="$NEW_JWT" \
  --dry-run=client -o yaml | kubectl apply -f -

# 3. Restart all pods (invalidates existing sessions)
kubectl rollout restart deployment -n riskuw
```

### Vault Token Rotation

```bash
# 1. Generate new root token
NEW_TOKEN=$(openssl rand -base64 32)

# 2. Update Vault (requires unsealed Vault)
kubectl exec -it vault-0 -n riskuw -- \
  vault token create -policy=root -ttl=8760h -display-name="root-rotation"

# 3. Update Kubernetes secret
kubectl create secret generic riskuw-secrets \
  --namespace riskuw \
  --from-literal=VAULT_TOKEN="$NEW_TOKEN" \
  --dry-run=client -o yaml | kubectl apply -f -

# 4. Restart pods using Vault
kubectl rollout restart deployment/riskuw-backend -n riskuw
kubectl rollout restart deployment/riskuw-worker -n riskuw
```

---

## Runbook: Incident Response

### Severity Levels

| Level | Definition | Response Time | Escalation |
|-------|------------|---------------|------------|
| SEV-1 | Complete outage, data loss | 15 min | Page on-call, notify leadership |
| SEV-2 | Major feature broken | 30 min | Page on-call |
| SEV-3 | Minor issue, workaround exists | 2 hours | Assign to team |
| SEV-4 | Cosmetic, non-urgent | Next business day | Track in backlog |

### SEV-1: Complete Outage

```bash
# 1. Acknowledge alert
# 2. Check cluster status
kubectl get nodes
kubectl get pods -A | grep -v Running

# 3. Check ingress
kubectl get ingress -n riskuw
kubectl logs -n ingress-nginx -l app.kubernetes.io/component=controller

# 4. Check database
kubectl exec -it postgresql-0 -n riskuw -- pg_isready

# 5. Check recent deployments
argocd app get riskuw-prod
git log --oneline -5

# 6. If deployment caused issue, rollback immediately
helm rollback riskuw -n riskuw

# 7. Communicate status
# Post to #incidents channel with template:
# "SEV-1: RiskUW production outage. Impact: [description]. Investigating. ETA: [time]"
```

### SEV-2: API Errors (5xx > 5%)

```bash
# 1. Check error rate
curl -s http://prometheus.monitoring.svc:9090/api/v1/query?query=sum(rate(http_requests_total{status=~"5.."}[5m]))/sum(rate(http_requests_total[5m]))

# 2. Check backend logs
kubectl logs -f deployment/riskuw-backend -n riskuw --tail=100 | grep ERROR

# 3. Check database connections
kubectl exec -it postgresql-0 -n riskuw -- \
  psql -U postgres -c "SELECT count(*) FROM pg_stat_activity WHERE state='active';"

# 4. Check resource limits
kubectl top pods -n riskuw

# 5. If resource exhaustion, scale up
kubectl scale deployment riskuw-backend --replicas=10 -n riskuw
```

### SEV-3: Slow Performance

```bash
# 1. Check latency metrics
curl -s "http://prometheus.monitoring.svc:9090/api/v1/query?query=histogram_quantile(0.95,sum(rate(http_request_duration_seconds_bucket[5m]))by(le))"

# 2. Check database slow queries
kubectl exec -it postgresql-0 -n riskuw -- \
  psql -U postgres -c "SELECT query, calls, mean_time FROM pg_stat_statements ORDER BY mean_time DESC LIMIT 10;"

# 3. Check for missing indexes
kubectl exec -it postgresql-0 -n riskuw -- \
  psql -U postgres -c "SELECT * FROM pg_stat_user_tables WHERE seq_scan > idx_scan;"

# 4. Add indexes or optimize queries
```

---

## Runbook: Security Incidents

### Suspected Breach

```bash
# 1. Isolate affected namespace
kubectl label namespace riskuw security.istio.io/tls-mode=istio --overwrite

# 2. Rotate all credentials (see Secrets Rotation runbook)

# 3. Enable audit logging
kubectl patch deployment riskuw-backend -n riskuw -p '{"spec":{"template":{"spec":{"containers":[{"name":"backend","env":[{"name":"AUDIT_LOG_LEVEL","value":"DEBUG"}]}]}}}}'

# 4. Review access logs
kubectl logs -n ingress-nginx -l app.kubernetes.io/component=controller | grep -E "(401|403|500)"

# 5. Check for anomalous activity
# Query audit_trail table for unusual patterns
```

### Vulnerability in Dependency

```bash
# 1. Check Trivy scan results
# GitHub Actions > Security Scan > Trivy Image Scan

# 2. Identify affected image
# 3. Update base image in Dockerfile
# 4. Rebuild and deploy
docker build --no-cache -t ghcr.io/org/riskuw/backend:v1.2.4 ./backend
docker push ghcr.io/org/riskuw/backend:v1.2.4

# 5. Update Helm values and deploy
sed -i 's/tag: v1.2.3/tag: v1.2.4/' helm/riskuw/values-prod.yaml
git commit -am "security: update base image for CVE-XXXX-XXXX"
git push
```

---

## Runbook: Cost Optimization

### Identify Oversized Resources

```bash
# Check resource requests vs usage
kubectl top pods -n riskuw --containers

# Check HPA recommendations
kubectl get hpa -n riskuw -o yaml | grep -A 5 "recommended"

# Use VPA (if installed)
kubectl get vpa -n riskuw
```

### Right-size Resources

```bash
# Update values.yaml with recommended values
# backend:
#   resources:
#     requests:
#       cpu: "250m"  # Was 500m
#       memory: "512Mi"  # Was 1Gi
#     limits:
#       cpu: "1000m"
#       memory: "1Gi"

helm upgrade riskuw . -f values-prod.yaml -n riskuw
```

### Clean Up Unused Resources

```bash
# Delete completed jobs older than 7 days
kubectl delete jobs -n riskuw --field-selector status.successful=1 --ignore-not-found=true

# Delete failed pods
kubectl delete pods -n riskuw --field-selector status.phase=Failed

# Delete unused PVCs
kubectl get pvc -n riskuw -o jsonpath='{.items[?(@.status.phase=="Available")].metadata.name}' | xargs kubectl delete pvc -n riskuw
```

---

## Monitoring & Alerting Runbooks

### Alert: High Error Rate

```bash
# Query
sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m])) > 0.05

# Runbook: SEV-2 incident response
```

### Alert: High Latency

```bash
# Query
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le)) > 5

# Runbook: SEV-3 incident response
```

### Alert: Pod OOMKilled

```bash
# Query
kube_pod_container_status_terminated_reason{reason="OOMKilled"} == 1

# Runbook:
# 1. Increase memory limit
# 2. Check for memory leaks in application
```

### Alert: Disk Pressure

```bash
# Query
kubelet_volume_stats_available_bytes / kubelet_volume_stats_capacity_bytes < 0.15

# Runbook:
# 1. Increase PVC size
# 2. Clean up logs/old data
# 3. Enable log rotation
```

### Alert: Certificate Expiring

```bash
# Query
certmanager_certificate_expiration_timestamp_seconds - time() < 86400 * 30

# Runbook: Certificate Renewal runbook
```

---

## Contact Information

| Role | Contact | Escalation |
|------|---------|------------|
| Platform On-Call | platform-oncall@riskuw.example.com | +1-555-0100 |
| Database Admin | dba@riskuw.example.com | +1-555-0101 |
| Security Team | security@riskuw.example.com | +1-555-0102 |
| Engineering Lead | eng-lead@riskuw.example.com | +1-555-0103 |

---

## References

- [Kubernetes Deployment Guide](../deployment/kubernetes.md)
- [Terraform Workflow](../deployment/terraform.md)
- [GitOps Process](../deployment/gitops.md)
- [Architecture Documentation](../architecture/tier3-platform.md)