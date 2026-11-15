terraform {
  backend "s3" {
    bucket         = "riskuw-terraform-state"
    key            = "prod/terraform.tfstate"
    region         = "eu-central-1"
    encrypt        = true
    dynamodb_table = "terraform-locks"
  }
}

module "riskuw" {
  source = "../../"

  environment            = "prod"
  region                 = "fsn1"
  domain_name            = "riskuw.example.com"
  hcloud_token           = var.hcloud_token
  ssh_public_key         = var.ssh_public_key
  db_password            = var.db_password
  redis_password         = var.redis_password
  vault_token            = var.vault_token
  grafana_admin_password = var.grafana_admin_password
  jwt_secret             = var.jwt_secret
  cloudflare_api_token   = var.cloudflare_api_token
  cloudflare_zone_id     = var.cloudflare_zone_id
  s3_access_key          = var.s3_access_key
  s3_secret_key          = var.s3_secret_key
  s3_endpoint            = var.s3_endpoint
  s3_bucket              = "riskuw-backups-prod"

  # Production-specific overrides
  kubernetes_version        = "1.28"
  node_pool_size            = 3
  node_pool_type            = "cx42"
  control_plane_type        = "cx31"
  postgres_server_type      = "cx42"
  postgres_storage_size     = 200
  prometheus_retention_days = 30
  prometheus_storage_size   = 50
  grafana_storage_size      = 10
  enable_managed_monitoring = false
  backup_schedule           = "0 2 * * *"
  backup_retention_days     = 30

  tags = {
    environment = "prod"
    project     = "riskuw"
    managed_by  = "terraform"
    cost_center = "production"
    backup      = "required"
    monitoring  = "critical"
  }
}