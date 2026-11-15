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

variable "kubernetes_cluster_name" {
  description = "Kubernetes cluster name"
  type        = string
}

variable "grafana_admin_password" {
  description = "Grafana admin password"
  type        = string
  sensitive   = true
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

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

# Prometheus volume
resource "hcloud_volume" "prometheus" {
  name       = "riskuw-${var.environment}-prometheus-data"
  size       = var.prometheus_storage_size
  labels     = merge(var.tags, { purpose = "prometheus-data" })
  format     = "ext4"
  automount  = false
}

# Prometheus Server
resource "hcloud_server" "prometheus" {
  name        = "riskuw-${var.environment}-prometheus"
  server_type = "cx42"
  image       = "ubuntu-22.04"
  labels      = merge(var.tags, { role = "prometheus", managed_by = "terraform" })

  user_data = templatefile("${path.module}/prometheus-server.yaml.tftpl", {
    retention_days  = var.prometheus_retention_days
    storage_size_gb = var.prometheus_storage_size
    environment     = var.environment
    cluster_name    = var.kubernetes_cluster_name
  })
}

# Attach volume to Prometheus server
resource "hcloud_volume_attachment" "prometheus" {
  volume_id = hcloud_volume.prometheus.id
  server_id = hcloud_server.prometheus.id
}

# Grafana volume
resource "hcloud_volume" "grafana" {
  name       = "riskuw-${var.environment}-grafana-data"
  size       = var.grafana_storage_size
  labels     = merge(var.tags, { purpose = "grafana-data" })
  format     = "ext4"
  automount  = false
}

# Grafana Server
resource "hcloud_server" "grafana" {
  name        = "riskuw-${var.environment}-grafana"
  server_type = "cx31"
  image       = "ubuntu-22.04"
  labels      = merge(var.tags, { role = "grafana", managed_by = "terraform" })

  user_data = templatefile("${path.module}/grafana-server.yaml.tftpl", {
    admin_password  = var.grafana_admin_password
    storage_size_gb = var.grafana_storage_size
    environment     = var.environment
    prometheus_host = hcloud_server.prometheus.ipv4_address
  })
}

# Attach volume to Grafana server
resource "hcloud_volume_attachment" "grafana" {
  volume_id = hcloud_volume.grafana.id
  server_id = hcloud_server.grafana.id
}

# Load Balancer for Grafana access
resource "hcloud_load_balancer" "grafana" {
  name               = "riskuw-${var.environment}-grafana-lb"
  load_balancer_type = "lb11"
  labels             = var.tags

  algorithm {
    type = "round_robin"
  }

  target {
    type      = "server"
    server_id = hcloud_server.grafana.id
  }
}

# Output values
output "prometheus_endpoint" {
  description = "Prometheus endpoint"
  value       = "http://${hcloud_server.prometheus.ipv4_address}:9090"
}

output "grafana_endpoint" {
  description = "Grafana endpoint"
  value       = "http://${hcloud_server.grafana.ipv4_address}:3000"
}

output "grafana_admin_password" {
  description = "Grafana admin password"
  value       = var.grafana_admin_password
  sensitive   = true
}

output "prometheus_server_ip" {
  description = "Prometheus server IP"
  value       = hcloud_server.prometheus.ipv4_address
}

output "grafana_server_ip" {
  description = "Grafana server IP"
  value       = hcloud_server.grafana.ipv4_address
}

output "grafana_lb_ip" {
  description = "Grafana load balancer IP"
  value       = hcloud_server.grafana.ipv4_address
}