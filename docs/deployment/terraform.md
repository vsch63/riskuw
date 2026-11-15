# RiskUW Terraform Deployment Guide

## Overview

This guide covers deploying RiskUW infrastructure using Terraform on Hetzner Cloud. The configuration creates VPC, Kubernetes cluster, databases, storage, DNS, and monitoring.

## Prerequisites

- Terraform >= 1.6
- Hetzner Cloud account with API token
- Cloudflare account (for DNS)
- AWS account (for remote state backend)
- SSH key pair

## Initial Setup

### 1. Create AWS Backend Resources

```bash
# Create S3 bucket for state
aws s3 mb s3://riskuw-terraform-state --region eu-central-1
aws s3api put-bucket-versioning --bucket riskuw-terraform-state --versioning-configuration Status=Enabled

# Create DynamoDB table for locking
aws dynamodb create-table \
  --table-name terraform-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region eu-central-1
```

### 2. Prepare Credentials

```bash
# Hetzner Cloud API token
export HCLOUD_TOKEN="your-hcloud-api-token"

# Cloudflare (optional)
export CLOUDFLARE_API_TOKEN="your-cloudflare-api-token"
export CLOUDFLARE_ZONE_ID="your-zone-id"

# SSH public key
export SSH_PUBLIC_KEY="$(cat ~/.ssh/id_ed25519.pub)"

# Generate secure passwords
export DB_PASSWORD="$(openssl rand -base64 32)"
export REDIS_PASSWORD="$(openssl rand -base64 32)"
export VAULT_TOKEN="$(openssl rand -base64 32)"
export GRAFANA_ADMIN_PASSWORD="$(openssl rand -base64 16)"
export JWT_SECRET="$(openssl rand -hex 32)"

# S3 for backups (optional)
export S3_ACCESS_KEY="your-s3-access-key"
export S3_SECRET_KEY="your-s3-secret-key"
export S3_ENDPOINT="https://s3.eu-central-1.amazonaws.com"
```

### 3. Create terraform.tfvars

```bash
cd terraform/envs/dev
cp ../../terraform.tfvars.example terraform.tfvars

# Edit with your values
cat > terraform.tfvars <<EOF
hcloud_token           = "$HCLOUD_TOKEN"
ssh_public_key         = "$SSH_PUBLIC_KEY"
db_password            = "$DB_PASSWORD"
redis_password         = "$REDIS_PASSWORD"
vault_token            = "$VAULT_TOKEN"
grafana_admin_password = "$GRAFANA_ADMIN_PASSWORD"
jwt_secret             = "$JWT_SECRET"
cloudflare_api_token   = "$CLOUDFLARE_API_TOKEN"
cloudflare_zone_id     = "$CLOUDFLARE_ZONE_ID"
s3_access_key          = "$S3_ACCESS_KEY"
s3_secret_key          = "$S3_SECRET_KEY"
s3_endpoint            = "$S3_ENDPOINT"
EOF
```

## Deployment

### Development Environment

```bash
cd terraform/envs/dev

# Initialize with remote backend
terraform init -backend-config=../../backend.hcl

# Plan
terraform plan -var-file=terraform.tfvars

# Apply
terraform apply -var-file=terraform.tfvars
```

### Staging Environment

```bash
cd terraform/envs/staging

terraform init -backend-config=../../backend.hcl
terraform plan -var-file=terraform.tfvars
terraform apply -var-file=terraform.tfvars
```

### Production Environment

```bash
cd terraform/envs/prod

terraform init -backend-config=../../backend.hcl
terraform plan -var-file=terraform.tfvars
terraform apply -var-file=terraform.tfvars
```

## Module Overview

### VPC Module (`modules/vpc/`)

Creates Hetzner Cloud Network with 4 subnets:

| Subnet | CIDR | Purpose |
|--------|------|---------|
| Public | 10.0.1.0/24 | Load balancers, ingress |
| Private | 10.0.2.0/24 | Application workloads |
| Database | 10.0.3.0/24 | Database servers |
| Monitoring | 10.0.4.0/24 | Prometheus, Grafana |

**Outputs:**
- `network_id` - VPC network ID
- `subnet_ids` - Map of subnet names to IDs

### Kubernetes Module (`modules/kubernetes/`)

Supports two modes:

**Managed Kubernetes (staging/prod):**
```hcl
enable_managed_kubernetes = true
```
Creates `hcloud_kubernetes_cluster` with node pools.

**K3s Self-Hosted (dev):**
```hcl
enable_managed_kubernetes = false
```
Creates control plane + worker servers with cloud-init.

**Outputs:**
- `cluster_endpoint` - Kubernetes API endpoint
- `cluster_ca_certificate` - CA cert (base64)
- `kubeconfig` - Full kubeconfig (managed only)
- `load_balancer_ip` - LB IP for DNS

### Database Module (`modules/database/`)

Supports managed and self-hosted modes:

**Managed (staging/prod):**
```hcl
enable_managed_database = true
```
Creates `hcloud_database` for PostgreSQL and Redis.

**Self-Hosted (dev):**
```hcl
enable_managed_database = false
```
Creates servers with cloud-init for PostgreSQL + Redis.

**Features:**
- Automated backups (managed)
- Custom backup script + cron (self-hosted)
- S3 upload for backups
- pgcrypto extension enabled

**Outputs:**
- `host`, `port`, `name`, `user`, `password` (PostgreSQL)
- `redis_host`, `redis_port`, `redis_password`

### Storage Module (`modules/storage/`)

**Production:** Uses external S3 (Hetzner Object Storage or AWS S3)

**Dev/Staging:** Self-hosted MinIO if no S3 credentials:
```hcl
# MinIO deployed on cx21 server
# Bucket auto-created on startup
```

**Outputs:**
- `endpoint`, `bucket`, `access_key`, `secret_key`
- `minio_endpoint` (dev/staging only)

### DNS Module (`modules/dns/`)

Manages Cloudflare DNS records:

| Record | Dev/Staging | Production |
|--------|-------------|------------|
| Main | `dev.riskuw.example.com` | `riskuw.example.com` |
| API | `api-dev.riskuw.example.com` | `api.riskuw.example.com` |
| Wildcard | `*.dev.riskuw.example.com` | N/A |
| WWW | `www.riskuw.example.com` | `www.riskuw.example.com` |
| K8s LB | `k8s-dev.riskuw.example.com` | `k8s.riskuw.example.com` |

All records proxied through Cloudflare (except K8s LB).

### Monitoring Module (`modules/monitoring/`)

Deploys self-hosted Prometheus + Grafana on dedicated servers:

**Prometheus:**
- Scrapes Kubernetes metrics via service discovery
- 7/14/30 day retention (dev/staging/prod)
- Persistent volume for data
- Alerting rules for common issues

**Grafana:**
- Pre-configured Prometheus datasource
- RiskUW overview dashboard
- Admin user with provided password
- Persistent volume for dashboards

**Load Balancer:** Exposes Grafana on ports 80/443

## Outputs

After deployment, retrieve important values:

```bash
# Kubernetes access
terraform output -raw kubeconfig > kubeconfig.yaml
export KUBECONFIG=kubeconfig.yaml

# Database connection
terraform output database_host
terraform output database_password

# Monitoring
terraform output grafana_endpoint
terraform output grafana_admin_password

# Storage
terraform output storage_endpoint
terraform output storage_access_key
```

## Deploying Applications

After infrastructure is ready, deploy the Helm chart:

```bash
# Get kubeconfig
terraform output -raw kubeconfig > kubeconfig.yaml
export KUBECONFIG=kubeconfig.yaml

# Deploy RiskUW
cd ../../helm/riskuw
helm upgrade --install riskuw . \
  -f values-dev.yaml \
  --namespace riskuw \
  --create-namespace
```

## Updating Infrastructure

```bash
# Plan changes
terraform plan -var-file=terraform.tfvars

# Apply changes
terraform apply -var-file=terraform.tfvars

# Target specific module
terraform apply -target=module.database -var-file=terraform.tfvars
```

## Destroying Infrastructure

**⚠️ Warning: This deletes all resources!**

```bash
# Destroy specific environment
cd terraform/envs/dev
terraform destroy -var-file=terraform.tfvars

# Or destroy everything
cd terraform
terraform destroy -var-file=envs/dev/terraform.tfvars
terraform destroy -var-file=envs/staging/terraform.tfvars
terraform destroy -var-file=envs/prod/terraform.tfvars
```

## State Management

### Remote State

State stored in S3 with DynamoDB locking:

```hcl
backend "s3" {
  bucket         = "riskuw-terraform-state"
  key            = "dev/terraform.tfstate"
  region         = "eu-central-1"
  encrypt        = true
  dynamodb_table = "terraform-locks"
}
```

### State Operations

```bash
# List resources
terraform state list

# Show resource
terraform state show module.kubernetes.hcloud_kubernetes_cluster.main

# Move resource
terraform state mv module.old.module.new.resource

# Remove from state (keep resource)
terraform state rm module.resource

# Force unlock (if stuck)
terraform force-unlock LOCK_ID
```

## Environment Differences

| Setting | Dev | Staging | Prod |
|---------|-----|---------|------|
| K8s Type | K3s | Managed | Managed |
| DB Type | Self-hosted | Managed | Managed |
| Nodes | 1 (cx21) | 2 (cx31) | 3 (cx42) |
| PG Instance | cx31 | db1-4-8 | db1-8-16 |
| PG Storage | 20 GB | 50 GB | 200 GB |
| Redis | cx21 | db1-2-4 | db1-2-4 |
| Prometheus Retention | 7d | 14d | 30d |
| Backup Retention | 7d | 14d | 30d |

## Security

### Network Isolation

- Separate subnets per tier
- Security groups implicitly via NetworkPolicies
- Database only accessible from private subnet
- Monitoring only accessible from monitoring subnet

### Secrets

- All sensitive variables marked `sensitive = true`
- Passwords generated via `openssl rand`
- Never commit `terraform.tfvars` to Git

### Access Control

- SSH keys managed via Hetzner
- API tokens with minimal permissions
- Terraform state encrypted in S3

## Troubleshooting

### Common Issues

#### Provider Authentication Failed

```bash
# Verify token
export HCLOUD_TOKEN="your-token"
hcloud context list
```

#### Resource Already Exists

```bash
# Import existing resource
terraform import module.vpc.hcloud_network.main existing-network-id
```

#### K3s Token Issues

For K3s mode, worker nodes need cluster token from control plane. This is handled via cloud-init but may require manual intervention on first boot.

#### State Lock Stuck

```bash
# Check lock
aws dynamodb get-item --table-name terraform-locks --key '{"LockID": {"S": "..."}}'

# Force unlock
terraform force-unlock <lock-id>
```

### Debugging

```bash
# Enable debug logging
export TF_LOG=DEBUG
terraform plan -var-file=terraform.tfvars

# Check provider version
terraform providers

# Validate configuration
terraform validate
```

## Cost Estimation

### Monthly Costs (Hetzner Cloud, EUR)

| Environment | K8s | Database | Monitoring | Storage | Total |
|-------------|-----|----------|------------|---------|-------|
| Dev | €4.15 | €12.00 | €18.00 | €4.15 | ~€38 |
| Staging | €60.00 | €60.00 | €18.00 | €4.15 | ~€142 |
| Production | €120.00 | €180.00 | €36.00 | €8.30 | ~€344 |

*Prices approximate, check [Hetzner pricing](https://www.hetzner.com/cloud) for current rates.*

## Best Practices

1. **Always plan before apply**
2. **Use separate state per environment**
3. **Review plan output carefully**
4. **Keep terraform.tfvars out of Git**
5. **Use modules for reusability**
6. **Pin provider versions**
7. **Run `terraform fmt` before commit**
8. **Document manual changes**
9. **Test in dev before staging/prod**
10. **Schedule regular `terraform plan` in CI**

## References

- [Hetzner Cloud Provider](https://registry.terraform.io/providers/hetznercloud/hcloud/latest/docs)
- [Kubernetes Provider](https://registry.terraform.io/providers/hashicorp/kubernetes/latest/docs)
- [Helm Provider](https://registry.terraform.io/providers/hashicorp/helm/latest/docs)
- [Remote State](https://www.terraform.io/language/settings/backends/s3)
- [Module Structure](https://www.terraform.io/language/modules)