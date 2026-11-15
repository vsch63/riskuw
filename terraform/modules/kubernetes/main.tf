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

variable "kubernetes_version" {
  description = "Kubernetes version"
  type        = string
  default     = "1.28"
}

variable "node_pool_size" {
  description = "Number of worker nodes"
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

variable "ssh_public_key" {
  description = "SSH public key for server access"
  type        = string
}

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

# SSH key for server access
resource "hcloud_ssh_key" "main" {
  name       = "riskuw-${var.environment}-ssh"
  public_key = var.ssh_public_key
  labels     = var.tags
}

# K3s Control Plane Server
resource "hcloud_server" "k3s_control_plane" {
  name        = "riskuw-${var.environment}-k3s-control"
  server_type = var.control_plane_type
  image       = "ubuntu-22.04"
  ssh_keys    = [hcloud_ssh_key.main.id]
  labels      = merge(var.tags, { role = "k3s-control-plane" })

  user_data = templatefile("${path.module}/k3s-control-plane.yaml.tftpl", {
    cluster_name = "riskuw-${var.environment}"
    k3s_version  = var.kubernetes_version
    k3s_args     = "--cluster-init --write-kubeconfig-mode 644"
  })
}

# K3s Worker Nodes
resource "hcloud_server" "k3s_worker" {
  count       = var.node_pool_size
  name        = "riskuw-${var.environment}-k3s-worker-${count.index}"
  server_type = var.node_pool_type
  image       = "ubuntu-22.04"
  ssh_keys    = [hcloud_ssh_key.main.id]
  labels      = merge(var.tags, { role = "k3s-worker" })

  user_data = templatefile("${path.module}/k3s-worker.yaml.tftpl", {
    cluster_name = "riskuw-${var.environment}"
    k3s_version  = var.kubernetes_version
    server_url   = "https://${hcloud_server.k3s_control_plane.ipv4_address}:6443"
    token        = "PLACEHOLDER_TOKEN"
  })
}

# Load Balancer for Kubernetes API
resource "hcloud_load_balancer" "kubernetes" {
  name               = "riskuw-${var.environment}-k8s-lb"
  load_balancer_type = "lb11"
  labels             = var.tags

  algorithm {
    type = "round_robin"
  }

  target {
    type      = "server"
    server_id = hcloud_server.k3s_control_plane.id
  }
}

# TLS certificate for K3s control plane
resource "tls_private_key" "k3s_ca" {
  algorithm = "RSA"
  rsa_bits  = 4096
}

resource "tls_self_signed_cert" "k3s_ca" {
  private_key_pem       = tls_private_key.k3s_ca.private_key_pem
  validity_period_hours = 87600 # 10 years
  subject {
    common_name  = "riskuw-${var.environment}-k3s-ca"
    organization = "RiskUW"
  }
  allowed_uses      = ["key_encipherment", "digital_signature", "cert_signing"]
  is_ca_certificate = true
}

# Output values
output "cluster_name" {
  description = "Kubernetes cluster name"
  value       = "riskuw-${var.environment}-k3s"
}

output "cluster_endpoint" {
  description = "Kubernetes API endpoint"
  value       = "https://${hcloud_server.k3s_control_plane.ipv4_address}:6443"
  sensitive   = true
}

output "cluster_ca_certificate" {
  description = "Kubernetes CA certificate (base64)"
  value       = base64encode(tls_self_signed_cert.k3s_ca.cert_pem)
  sensitive   = true
}

output "client_certificate" {
  description = "Client certificate (base64)"
  value       = ""
  sensitive   = true
}

output "client_key" {
  description = "Client key (base64)"
  value       = ""
  sensitive   = true
}

output "kubeconfig" {
  description = "Kubeconfig for cluster access"
  value       = ""
  sensitive   = true
}

output "load_balancer_ip" {
  description = "Load balancer IP address"
  value       = hcloud_server.k3s_control_plane.ipv4_address
}

output "ssh_key_name" {
  description = "SSH key name"
  value       = hcloud_ssh_key.main.name
}