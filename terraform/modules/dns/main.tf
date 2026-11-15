variable "hcloud_token" {
  description = "Hetzner Cloud API token"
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

variable "domain_name" {
  description = "Base domain name"
  type        = string
  default     = "riskuw.example.com"
}

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "kubernetes_lb_ip" {
  description = "Kubernetes load balancer IP address"
  type        = string
}

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}

# DNS records using Hetzner DNS (if domain is managed by Hetzner)
# Note: Hetzner DNS is managed separately, not via hcloud provider
# For Cloudflare, we use the cloudflare provider

# Cloudflare DNS records (when Cloudflare credentials provided)
resource "cloudflare_record" "main" {
  count = var.cloudflare_api_token != "" && var.cloudflare_zone_id != "" ? 1 : 0

  zone_id = var.cloudflare_zone_id
  name    = var.environment == "prod" ? "@" : var.environment
  value   = var.kubernetes_lb_ip
  type    = "A"
  ttl     = 300
  proxied = true
}

resource "cloudflare_record" "api" {
  count = var.cloudflare_api_token != "" && var.cloudflare_zone_id != "" ? 1 : 0

  zone_id = var.cloudflare_zone_id
  name    = var.environment == "prod" ? "api" : "api-${var.environment}"
  value   = var.kubernetes_lb_ip
  type    = "A"
  ttl     = 300
  proxied = true
}

resource "cloudflare_record" "wildcard" {
  count = var.cloudflare_api_token != "" && var.cloudflare_zone_id != "" && var.environment != "prod" ? 1 : 0

  zone_id = var.cloudflare_zone_id
  name    = "*.${var.environment}"
  value   = var.kubernetes_lb_ip
  type    = "A"
  ttl     = 300
  proxied = true
}

resource "cloudflare_record" "www" {
  count = var.cloudflare_api_token != "" && var.cloudflare_zone_id != "" ? 1 : 0

  zone_id = var.cloudflare_zone_id
  name    = "www"
  value   = var.kubernetes_lb_ip
  type    = "A"
  ttl     = 300
  proxied = true
}

# CNAME for Kubernetes load balancer hostname (if using managed K8s)
resource "cloudflare_record" "k8s_lb" {
  count = var.cloudflare_api_token != "" && var.cloudflare_zone_id != "" ? 1 : 0

  zone_id = var.cloudflare_zone_id
  name    = "k8s-${var.environment}"
  value   = var.kubernetes_lb_ip
  type    = "A"
  ttl     = 300
  proxied = false
}

# Output values
output "zone_id" {
  description = "DNS zone ID"
  value       = var.cloudflare_zone_id
}

output "name_servers" {
  description = "DNS name servers"
  value       = var.cloudflare_api_token != "" ? ["ns1.cloudflare.com", "ns2.cloudflare.com"] : ["ns1.hetzner.com", "ns2.hetzner.com", "ns3.hetzner.com"]
}

output "domain" {
  description = "Full domain for environment"
  value       = var.environment == "prod" ? var.domain_name : "${var.environment}.${var.domain_name}"
}

output "api_domain" {
  description = "API domain for environment"
  value       = var.environment == "prod" ? "api.${var.domain_name}" : "api-${var.environment}.${var.domain_name}"
}