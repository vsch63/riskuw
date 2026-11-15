output "vpc_id" {
  description = "ID of the VPC network"
  value       = module.vpc.network_id
}

output "vpc_subnet_ids" {
  description = "IDs of the VPC subnets"
  value       = module.vpc.subnet_ids
}

output "kubernetes_cluster_endpoint" {
  description = "Kubernetes cluster API endpoint"
  value       = module.kubernetes.cluster_endpoint
  sensitive   = true
}

output "kubernetes_cluster_ca_certificate" {
  description = "Kubernetes cluster CA certificate"
  value       = module.kubernetes.cluster_ca_certificate
  sensitive   = true
}

output "kubernetes_kubeconfig" {
  description = "Kubernetes kubeconfig for cluster access"
  value       = module.kubernetes.kubeconfig
  sensitive   = true
}

output "database_host" {
  description = "Database host address"
  value       = module.database.host
}

output "database_port" {
  description = "Database port"
  value       = module.database.port
}

output "database_name" {
  description = "Database name"
  value       = module.database.name
}

output "database_user" {
  description = "Database username"
  value       = module.database.user
}

output "database_password" {
  description = "Database password"
  value       = module.database.password
  sensitive   = true
}

output "redis_host" {
  description = "Redis host address"
  value       = module.database.redis_host
}

output "redis_port" {
  description = "Redis port"
  value       = module.database.redis_port
}

output "redis_password" {
  description = "Redis password"
  value       = module.database.redis_password
  sensitive   = true
}

output "storage_endpoint" {
  description = "S3-compatible storage endpoint"
  value       = module.storage.endpoint
}

output "storage_bucket" {
  description = "S3 bucket name"
  value       = module.storage.bucket
}

output "storage_access_key" {
  description = "S3 access key"
  value       = module.storage.access_key
  sensitive   = true
}

output "storage_secret_key" {
  description = "S3 secret key"
  value       = module.storage.secret_key
  sensitive   = true
}

output "dns_zone_id" {
  description = "DNS zone ID"
  value       = module.dns.zone_id
}

output "dns_name_servers" {
  description = "DNS name servers"
  value       = module.dns.name_servers
}

output "prometheus_endpoint" {
  description = "Prometheus endpoint"
  value       = module.monitoring.prometheus_endpoint
}

output "grafana_endpoint" {
  description = "Grafana endpoint"
  value       = module.monitoring.grafana_endpoint
}

output "grafana_admin_password" {
  description = "Grafana admin password"
  value       = module.monitoring.grafana_admin_password
  sensitive   = true
}