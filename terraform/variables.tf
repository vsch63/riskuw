variable "hcloud_token" {
  description = "Hetzner Cloud API token"
  type        = string
  sensitive   = true
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging, or prod."
  }
}

variable "region" {
  description = "Hetzner Cloud region"
  type        = string
  default     = "fsn1"
}

variable "domain_name" {
  description = "Base domain name for the environment"
  type        = string
  default     = "riskuw.example.com"
}

variable "ssh_public_key" {
  description = "SSH public key for server access"
  type        = string
}

variable "db_password" {
  description = "Database password"
  type        = string
  sensitive   = true
}

variable "redis_password" {
  description = "Redis password"
  type        = string
  sensitive   = true
}

variable "vault_token" {
  description = "Vault root token"
  type        = string
  sensitive   = true
}

variable "grafana_admin_password" {
  description = "Grafana admin password"
  type        = string
  sensitive   = true
}

variable "jwt_secret" {
  description = "JWT secret for authentication"
  type        = string
  sensitive   = true
}

variable "cloudflare_api_token" {
  description = "Cloudflare API token for DNS management"
  type        = string
  sensitive   = true
  default     = ""
}

variable "cloudflare_zone_id" {
  description = "Cloudflare zone ID for DNS management"
  type        = string
  default     = ""
}

variable "s3_access_key" {
  description = "S3-compatible storage access key"
  type        = string
  sensitive   = true
  default     = ""
}

variable "s3_secret_key" {
  description = "S3-compatible storage secret key"
  type        = string
  sensitive   = true
  default     = ""
}

variable "s3_endpoint" {
  description = "S3-compatible storage endpoint"
  type        = string
  default     = "https://s3.eu-central-1.amazonaws.com"
}

variable "s3_bucket" {
  description = "S3 bucket for backups and artifacts"
  type        = string
  default     = "riskuw-backups"
}

variable "kubernetes_version" {
  description = "Kubernetes version for managed cluster"
  type        = string
  default     = "1.28"
}

variable "node_pool_size" {
  description = "Number of worker nodes in the Kubernetes cluster"
  type        = number
  default     = 3
}

variable "node_pool_type" {
  description = "Hetzner server type for worker nodes"
  type        = string
  default     = "cx42"
}

variable "control_plane_type" {
  description = "Hetzner server type for control plane (K3s)"
  type        = string
  default     = "cx31"
}

variable "postgres_version" {
  description = "PostgreSQL version for managed database"
  type        = string
  default     = "16"
}

variable "postgres_server_type" {
  description = "Hetzner server type for self-hosted PostgreSQL"
  type        = string
  default     = "cx31"
}

variable "postgres_storage_size" {
  description = "PostgreSQL storage size in GB"
  type        = number
  default     = 100
}

variable "prometheus_retention_days" {
  description = "Prometheus data retention in days"
  type        = number
  default     = 30
}

variable "prometheus_storage_size" {
  description = "Prometheus storage size in GB"
  type        = number
  default     = 50
}

variable "grafana_storage_size" {
  description = "Grafana storage size in GB"
  type        = number
  default     = 10
}

variable "enable_managed_monitoring" {
  description = "Use managed Prometheus/Grafana (not implemented, uses self-hosted)"
  type        = bool
  default     = false
}

variable "backup_schedule" {
  description = "Cron schedule for database backups"
  type        = string
  default     = "0 2 * * *"
}

variable "backup_retention_days" {
  description = "Number of days to retain backups"
  type        = number
  default     = 14
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default = {
    project    = "riskuw"
    managed_by = "terraform"
  }
}