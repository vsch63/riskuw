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

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

resource "hcloud_network" "main" {
  name     = "riskuw-${var.environment}-vpc"
  ip_range = "10.0.0.0/16"
  labels   = var.tags
}

resource "hcloud_network_subnet" "public" {
  network_id   = hcloud_network.main.id
  type         = "cloud"
  ip_range     = "10.0.1.0/24"
  network_zone = var.region
}

resource "hcloud_network_subnet" "private" {
  network_id   = hcloud_network.main.id
  type         = "cloud"
  ip_range     = "10.0.2.0/24"
  network_zone = var.region
}

resource "hcloud_network_subnet" "database" {
  network_id   = hcloud_network.main.id
  type         = "cloud"
  ip_range     = "10.0.3.0/24"
  network_zone = var.region
}

resource "hcloud_network_subnet" "monitoring" {
  network_id   = hcloud_network.main.id
  type         = "cloud"
  ip_range     = "10.0.4.0/24"
  network_zone = var.region
}

output "network_id" {
  description = "ID of the VPC network"
  value       = hcloud_network.main.id
}

output "network_name" {
  description = "Name of the VPC network"
  value       = hcloud_network.main.name
}

output "network_ip_range" {
  description = "IP range of the VPC network"
  value       = hcloud_network.main.ip_range
}

output "subnet_ids" {
  description = "Map of subnet names to IDs"
  value = {
    public     = hcloud_network_subnet.public.id
    private    = hcloud_network_subnet.private.id
    database   = hcloud_network_subnet.database.id
    monitoring = hcloud_network_subnet.monitoring.id
  }
}

output "subnet_ip_ranges" {
  description = "Map of subnet names to IP ranges"
  value = {
    public     = hcloud_network_subnet.public.ip_range
    private    = hcloud_network_subnet.private.ip_range
    database   = hcloud_network_subnet.database.ip_range
    monitoring = hcloud_network_subnet.monitoring.ip_range
  }
}