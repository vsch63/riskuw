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

variable "vpc_network_id" {
  description = "VPC network ID"
  type        = string
}

variable "vpc_subnet_ids" {
  description = "Map of VPC subnet IDs"
  type        = map(string)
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

variable "postgres_version" {
  description = "PostgreSQL version"
  type        = string
  default     = "16"
}

variable "postgres_server_type" {
  description = "Hetzner server type for PostgreSQL"
  type        = string
  default     = "cx31"
}

variable "redis_server_type" {
  description = "Hetzner server type for Redis"
  type        = string
  default     = "cx21"
}

variable "postgres_storage_size" {
  description = "PostgreSQL storage size in GB"
  type        = number
  default     = 100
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

variable "s3_bucket" {
  description = "S3 bucket for backups"
  type        = string
  default     = ""
}

variable "s3_endpoint" {
  description = "S3 endpoint for backups"
  type        = string
  default     = ""
}

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

# PostgreSQL volume
resource "hcloud_volume" "postgres" {
  name       = "riskuw-${var.environment}-postgres-data"
  size       = var.postgres_storage_size
  labels     = merge(var.tags, { purpose = "postgres-data" })
  format     = "ext4"
  automount  = false
}

# Self-hosted PostgreSQL (on dedicated server)
resource "hcloud_server" "postgres" {
  name        = "riskuw-${var.environment}-postgres"
  server_type = var.postgres_server_type
  image       = "ubuntu-22.04"
  labels      = merge(var.tags, { role = "postgres", managed_by = "terraform" })

  user_data = templatefile("${path.module}/postgres-server.yaml.tftpl", {
    db_password       = var.db_password
    postgres_version  = var.postgres_version
    backup_schedule   = var.backup_schedule
    backup_retention  = var.backup_retention_days
    s3_bucket         = var.s3_bucket
    s3_endpoint       = var.s3_endpoint
    backup_dir        = "/backups"
  })
}

# Attach volume to PostgreSQL server
resource "hcloud_volume_attachment" "postgres" {
  volume_id = hcloud_volume.postgres.id
  server_id = hcloud_server.postgres.id
}

# Redis volume
resource "hcloud_volume" "redis" {
  name       = "riskuw-${var.environment}-redis-data"
  size       = 10
  labels     = merge(var.tags, { purpose = "redis-data" })
  format     = "ext4"
  automount  = false
}

# Self-hosted Redis (on dedicated server)
resource "hcloud_server" "redis" {
  name        = "riskuw-${var.environment}-redis"
  server_type = var.redis_server_type
  image       = "ubuntu-22.04"
  labels      = merge(var.tags, { role = "redis", managed_by = "terraform" })

  user_data = templatefile("${path.module}/redis-server.yaml.tftpl", {
    redis_password = var.redis_password
  })
}

# Attach volume to Redis server
resource "hcloud_volume_attachment" "redis" {
  volume_id = hcloud_volume.redis.id
  server_id = hcloud_server.redis.id
}

# Output values
output "host" {
  description = "Database host address"
  value       = hcloud_server.postgres.ipv4_address
}

output "port" {
  description = "Database port"
  value       = 5432
}

output "name" {
  description = "Database name"
  value       = "uw_platform"
}

output "user" {
  description = "Database username"
  value       = "uw_user"
}

output "password" {
  description = "Database password"
  value       = var.db_password
  sensitive   = true
}

output "redis_host" {
  description = "Redis host address"
  value       = hcloud_server.redis.ipv4_address
}

output "redis_port" {
  description = "Redis port"
  value       = 6379
}

output "redis_password" {
  description = "Redis password"
  value       = var.redis_password
  sensitive   = true
}