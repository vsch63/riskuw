# RiskUW Terraform Infrastructure

This directory contains Terraform configuration for deploying RiskUW platform infrastructure on Hetzner Cloud.

## Structure

```
terraform/
├── main.tf                    # Root module orchestrating all submodules
├── versions.tf                # Provider requirements and backend configuration
├── variables.tf               # Input variables
├── outputs.tf                 # Output values
├── backend.hcl                # Remote state backend configuration
├── terraform.tfvars.example   # Example variable values
├── modules/
│   ├── vpc/                   # VPC network and subnets
│   ├── kubernetes/            # Kubernetes cluster (managed or K3s)
│   ├── database/              # PostgreSQL and Redis (managed or self-hosted)
│   ├── storage/               # S3-compatible object storage
│   ├── dns/                   # DNS records (Cloudflare)
│   └── monitoring/            # Prometheus and Grafana
└── envs/
    ├── dev/                   # Development environment
    ├── staging/               # Staging environment
    └── prod/                  # Production environment
```

## Prerequisites

- Terraform >= 1.6
- Hetzner Cloud account and API token
- Cloudflare account (optional, for DNS management)
- S3-compatible storage (optional, for backups)
- SSH key pair for server access

## Quick Start

1. **Initialize Terraform with remote backend:**
   ```bash
   cd terraform/envs/dev
   terraform init -backend-config=../../backend.hcl
   ```

2. **Create terraform.tfvars with your values:**
   ```bash
   cp ../../terraform.tfvars.example terraform.tfvars
   # Edit terraform.tfvars with your actual values
   ```

3. **Plan the deployment:**
   ```bash
   terraform plan -var-file=terraform.tfvars
   ```

4. **Apply the configuration:**
   ```bash
   terraform apply -var-file=terraform.tfvars
   ```

## Environment Configurations

Each environment has different defaults:

| Setting | Dev | Staging | Prod |
|---------|-----|---------|------|
| K8s Type | K3s (self-hosted) | Managed | Managed |
| DB Type | Self-hosted | Managed | Managed |
| Node Count | 1 | 2 | 3 |
| Node Type | cx21 | cx31 | cx42 |
| PG Instance | db1-2-4 | db1-4-8 | db1-8-16 |
| PG Storage | 20 GB | 50 GB | 200 GB |
| Prometheus Retention | 7 days | 14 days | 30 days |
| Backup Retention | 7 days | 14 days | 30 days |

## Modules

### VPC Module
Creates Hetzner Cloud Network with subnets:
- Public (10.0.1.0/24) - Load balancers, ingress
- Private (10.0.2.0/24) - Application workloads
- Database (10.0.3.0/24) - Database servers
- Monitoring (10.0.4.0/24) - Monitoring stack

### Kubernetes Module
Supports two modes:
- **Managed**: Hetzner `hcloud_kubernetes_cluster` (recommended for staging/prod)
- **K3s**: Self-hosted K3s on Hetzner servers (cost-effective for dev)

### Database Module
Supports two modes:
- **Managed**: Hetzner Managed PostgreSQL and Redis
- **Self-hosted**: PostgreSQL and Redis on dedicated servers

### Storage Module
- **Production**: Hetzner Object Storage or AWS S3
- **Dev/Staging**: Self-hosted MinIO (if no S3 credentials provided)

### DNS Module
Manages Cloudflare DNS records for:
- Main domain (A record to K8s load balancer)
- API subdomain
- Wildcard for dev/staging environments
- www subdomain

### Monitoring Module
Self-hosted Prometheus and Grafana on dedicated servers with:
- Prometheus scraping Kubernetes metrics
- Grafana with pre-configured RiskUW dashboards
- Alerting rules for common issues

## Remote State

State is stored in S3 with DynamoDB locking:
- Bucket: `riskuw-terraform-state`
- Key: `{env}/terraform.tfstate`
- Region: `eu-central-1`
- Lock table: `terraform-locks`

## Required AWS Resources

Before running Terraform, create these AWS resources:
1. S3 bucket `riskuw-terraform-state` with versioning enabled
2. DynamoDB table `terraform-locks` with partition key `LockID` (string)

## Cost Optimization

- Dev uses K3s and self-hosted databases to minimize costs
- Staging uses managed services but smaller instances
- Prod uses managed services with HA configurations

## Security

- All sensitive values marked as `sensitive = true`
- SSH keys managed via Hetzner
- Database passwords passed as variables
- Network isolation via Hetzner Cloud Networks
- Load balancers with health checks

## Updating Infrastructure

```bash
# Plan changes
terraform plan -var-file=terraform.tfvars

# Apply changes
terraform apply -var-file=terraform.tfvars

# Destroy (use with caution!)
terraform destroy -var-file=terraform.tfvars
```

## Troubleshooting

### State Lock Issues
```bash
# Force unlock if stuck
terraform force-unlock <lock-id>
```

### Provider Issues
```bash
# Reinitialize providers
terraform init -upgrade
```

### K3s Token Issues
For K3s mode, the worker nodes need the cluster token from the control plane. This is handled via cloud-init but may require manual intervention on first boot.

## Integration with Helm

After infrastructure is deployed, deploy the RiskUW Helm chart:

```bash
# Get kubeconfig
terraform output -raw kubeconfig > kubeconfig.yaml
export KUBECONFIG=kubeconfig.yaml

# Deploy Helm chart
cd ../../helm/riskuw
helm upgrade --install riskuw . -f values-dev.yaml --namespace riskuw --create-namespace
```