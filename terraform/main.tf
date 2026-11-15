provider "kubernetes" {
  host                   = module.kubernetes.cluster_endpoint
  cluster_ca_certificate = base64decode(module.kubernetes.cluster_ca_certificate)
  client_certificate     = base64decode(module.kubernetes.client_certificate)
  client_key             = base64decode(module.kubernetes.client_key)
}

provider "helm" {
  kubernetes {
    host                   = module.kubernetes.cluster_endpoint
    cluster_ca_certificate = base64decode(module.kubernetes.cluster_ca_certificate)
    client_certificate     = base64decode(module.kubernetes.client_certificate)
    client_key             = base64decode(module.kubernetes.client_key)
  }
}

locals {
  common_tags = merge(var.tags, {
    environment = var.environment
  })
}

module "vpc" {
  source = "./modules/vpc"

  hcloud_token = var.hcloud_token
  region       = var.region
  environment  = var.environment
  tags         = local.common_tags
}

module "kubernetes" {
  source = "./modules/kubernetes"

  hcloud_token       = var.hcloud_token
  region             = var.region
  environment        = var.environment
  vpc_network_id     = module.vpc.network_id
  vpc_subnet_ids     = module.vpc.subnet_ids
  kubernetes_version = var.kubernetes_version
  node_pool_size     = var.node_pool_size
  node_pool_type     = var.node_pool_type
  control_plane_type = var.control_plane_type
  ssh_public_key     = var.ssh_public_key
  tags               = local.common_tags
}

module "database" {
  source = "./modules/database"

  hcloud_token            = var.hcloud_token
  region                  = var.region
  environment             = var.environment
  vpc_network_id          = module.vpc.network_id
  vpc_subnet_ids          = module.vpc.subnet_ids
  db_password             = var.db_password
  redis_password          = var.redis_password
  postgres_version        = var.postgres_version
  postgres_server_type    = var.postgres_server_type
  postgres_storage_size   = var.postgres_storage_size
  backup_schedule         = var.backup_schedule
  backup_retention_days   = var.backup_retention_days
  s3_bucket               = var.s3_bucket
  s3_endpoint             = var.s3_endpoint
  tags                    = local.common_tags
}

module "storage" {
  source = "./modules/storage"

  hcloud_token  = var.hcloud_token
  region        = var.region
  environment   = var.environment
  s3_access_key = var.s3_access_key
  s3_secret_key = var.s3_secret_key
  s3_endpoint   = var.s3_endpoint
  s3_bucket     = var.s3_bucket
  tags          = local.common_tags
}

module "dns" {
  source = "./modules/dns"

  hcloud_token         = var.hcloud_token
  cloudflare_api_token = var.cloudflare_api_token
  cloudflare_zone_id   = var.cloudflare_zone_id
  domain_name          = var.domain_name
  environment          = var.environment
  kubernetes_lb_ip     = module.kubernetes.load_balancer_ip
  tags                 = local.common_tags
}

module "monitoring" {
  source = "./modules/monitoring"

  hcloud_token              = var.hcloud_token
  region                    = var.region
  environment               = var.environment
  vpc_network_id            = module.vpc.network_id
  vpc_subnet_ids            = module.vpc.subnet_ids
  kubernetes_cluster_name   = module.kubernetes.cluster_name
  grafana_admin_password    = var.grafana_admin_password
  prometheus_retention_days = var.prometheus_retention_days
  prometheus_storage_size   = var.prometheus_storage_size
  grafana_storage_size      = var.grafana_storage_size
  enable_managed_monitoring = var.enable_managed_monitoring
  tags                      = local.common_tags
}