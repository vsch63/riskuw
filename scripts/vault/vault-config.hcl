// ─────────────────────────────────────────────────────────────────────────────
// Vault server configuration — production mode (no -dev flag)
//
// Persistence: file storage on the riskuw_vault_data volume.
// Unseal:     scripts/vault/entrypoint.sh auto-unseals from the stored key.
//             For true enterprise HA, configure a cloud seal such as
//             seal "awskms" { ... } with IAM-bound auto-unseal.
// TLS:        Disabled here because Vault only listens inside the Docker
//             network. Terminate TLS at the host nginx edge and reach it
//             via an authenticated path if you ever expose 8200 externally.
// ─────────────────────────────────────────────────────────────────────────────

storage "file" {
  path = "/vault/data"
}

listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = true
}

api_addr     = "http://vault:8200"
cluster_addr = "http://vault:8201"
ui           = true
disable_mlock = false  # requires IPC_LOCK capability (set in docker-compose)
