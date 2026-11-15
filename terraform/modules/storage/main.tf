variable "hcloud_token" {
  description = "Hetzner Cloud API token"
  type        = string
  sensitive   = true
}

variable "region" {
  description = "Hetzner Cloud region"
  type        = string
  default     = "fsn1"
}

variable "environment" {
  description = "Environment name"
  type        = string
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

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

# Hetzner Object Storage bucket (if using Hetzner)
# Note: Hetzner Object Storage is managed via their API, not directly via Terraform hcloud provider
# This creates the bucket configuration for use with s3cmd/awscli

# For AWS S3, we'd use aws_s3_bucket resource
# For Hetzner, we document the configuration

# MinIO self-hosted option (for dev/staging)
resource "hcloud_server" "minio" {
  count = var.environment != "prod" && var.s3_access_key == "" ? 1 : 0

  name        = "riskuw-${var.environment}-minio"
  server_type = "cx21"
  image       = "ubuntu-22.04"
  labels      = merge(var.tags, { role = "minio", managed_by = "terraform" })

  user_data = templatefile("${path.module}/minio-server.yaml.tftpl", {
    access_key = var.s3_access_key != "" ? var.s3_access_key : "minioadmin"
    secret_key = var.s3_secret_key != "" ? var.s3_secret_key : "minioadmin123"
    bucket     = var.s3_bucket
  })
}

# MinIO bucket creation script (runs on server)
# For production, use Hetzner Object Storage or AWS S3 directly

output "endpoint" {
  description = "S3-compatible storage endpoint"
  value       = var.s3_endpoint
}

output "bucket" {
  description = "S3 bucket name"
  value       = var.s3_bucket
}

output "access_key" {
  description = "S3 access key"
  value       = var.s3_access_key != "" ? var.s3_access_key : (var.environment != "prod" ? "minioadmin" : "")
  sensitive   = true
}

output "secret_key" {
  description = "S3 secret key"
  value       = var.s3_secret_key != "" ? var.s3_secret_key : (var.environment != "prod" ? "minioadmin123" : "")
  sensitive   = true
}

output "minio_endpoint" {
  description = "MinIO endpoint (for dev/staging)"
  value       = var.environment != "prod" && var.s3_access_key == "" ? "http://${hcloud_server.minio[0].ipv4_address}:9000" : ""
}