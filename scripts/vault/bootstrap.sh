#!/bin/bash
# Vault bootstrap — one-shot provisioning of KV v2 + AppRole for the app.
#
# Runs against an unsealed Vault server (via `docker compose run --rm vault-init`).
# Idempotent: safe to re-run. Writes credentials to $STATE_DIR/approle.env
# for you to copy into .env:
#
#     VAULT_ROLE_ID=<role-id>
#     VAULT_SECRET_ID=<secret-id>
#
set -euo pipefail

export VAULT_ADDR="${VAULT_ADDR:-http://vault:8200}"
STATE_DIR="${STATE_DIR:-/vault/file}"

# ── Root token ──────────────────────────────────────────────────────────────
if [ -f "$STATE_DIR/root-token" ]; then
  export VAULT_TOKEN="$(cat "$STATE_DIR/root-token")"
elif [ -n "${VAULT_ROOT_TOKEN:-}" ]; then
  export VAULT_TOKEN="$VAULT_ROOT_TOKEN"
else
  echo "ERROR: no root token found. The vault container stores one at" >&2
  echo "$STATE_DIR/root-token after first init. If init ran with an external" >&2
  echo "root token, pass it via VAULT_ROOT_TOKEN." >&2
  exit 1
fi

# Unsealed check.
if ! vault status -format=json 2>/dev/null | grep -q '"sealed": *false'; then
  echo "ERROR: Vault is sealed or unreachable at $VAULT_ADDR" >&2
  exit 1
fi

# ── Secrets engine + auth method (idempotent) ───────────────────────────────
vault secrets enable -path=secret kv-v2 2>/dev/null || true
vault auth enable approle 2>/dev/null || true

# ── Least-privilege policy: read/list only under secret/riskuw/* ────────────
cat > /tmp/riskuw-app.hcl <<'EOF'
path "secret/data/riskuw/*" {
  capabilities = ["read", "list"]
}
path "secret/metadata/riskuw/*" {
  capabilities = ["read", "list"]
}
EOF
vault policy write riskuw-app /tmp/riskuw-app.hcl

# ── AppRole: long-lived secret id, renewing token ───────────────────────────
vault write auth/approle/role/riskuw-app \
  token_policies="riskuw-app" \
  secret_id_ttl=0 \
  token_num_uses=0 \
  token_ttl=1h \
  token_max_ttl=24h

ROLE_ID="$(vault read -field=role_id auth/approle/role/riskuw-app/role-id)"
SECRET_ID="$(vault write -f -field=secret_id auth/approle/role/riskuw-app/secret-id)"

# ── Write credentials for the operator ──────────────────────────────────────
: > "$STATE_DIR/approle.env"
printf 'VAULT_ROLE_ID=%s\n'  "$ROLE_ID"  >> "$STATE_DIR/approle.env"
printf 'VAULT_SECRET_ID=%s\n' "$SECRET_ID" >> "$STATE_DIR/approle.env"
chmod 600 "$STATE_DIR/approle.env"

# ── Seed environment secrets for prod, staging, dev ────────────────────────
# These are the paths expected by config.py:_resolve_secrets()
# Path format: secret/data/riskuw/{env}/{secret_name}
# Each secret has a "value" key containing the actual secret

generate_secret() {
  local name="$1"
  local value="$2"
  local env="$3"
  vault kv put "secret/riskuw/${env}/${name}" value="${value}" >/dev/null
  echo "  ✓ Seeded ${env}/${name}"
}

# Generate random secrets if not provided
# Allow override via env vars for CI/reproducibility
PROD_JWT_SECRET="${PROD_JWT_SECRET:-$(openssl rand -hex 32)}"
PROD_DB_PASSWORD="${PROD_DB_PASSWORD:-$(openssl rand -base64 32)}"
PROD_SMTP_PASSWORD="${PROD_SMTP_PASSWORD:-$(openssl rand -base64 32)}"
PROD_ANTHROPIC_API_KEY="${PROD_ANTHROPIC_API_KEY:-}"
PROD_MEDICAL_ENCRYPTION_KEY="${PROD_MEDICAL_ENCRYPTION_KEY:-$(openssl rand -hex 32)}"

STAGING_JWT_SECRET="${STAGING_JWT_SECRET:-$(openssl rand -hex 32)}"
STAGING_DB_PASSWORD="${STAGING_DB_PASSWORD:-$(openssl rand -base64 32)}"
STAGING_SMTP_PASSWORD="${STAGING_SMTP_PASSWORD:-$(openssl rand -base64 32)}"
STAGING_ANTHROPIC_API_KEY="${STAGING_ANTHROPIC_API_KEY:-}"
STAGING_MEDICAL_ENCRYPTION_KEY="${STAGING_MEDICAL_ENCRYPTION_KEY:-$(openssl rand -hex 32)}"

DEV_JWT_SECRET="${DEV_JWT_SECRET:-$(openssl rand -hex 32)}"
DEV_DB_PASSWORD="${DEV_DB_PASSWORD:-$(openssl rand -base64 32)}"
DEV_SMTP_PASSWORD="${DEV_SMTP_PASSWORD:-$(openssl rand -base64 32)}"
DEV_ANTHROPIC_API_KEY="${DEV_ANTHROPIC_API_KEY:-}"
DEV_MEDICAL_ENCRYPTION_KEY="${DEV_MEDICAL_ENCRYPTION_KEY:-$(openssl rand -hex 32)}"

echo
echo "🌱 Seeding environment secrets..."

# Production
generate_secret "jwt_secret" "${PROD_JWT_SECRET}" "prod"
generate_secret "db_password" "${PROD_DB_PASSWORD}" "prod"
generate_secret "smtp_password" "${PROD_SMTP_PASSWORD}" "prod"
generate_secret "medical_document_encryption_key" "${PROD_MEDICAL_ENCRYPTION_KEY}" "prod"
[ -n "${PROD_ANTHROPIC_API_KEY}" ] && generate_secret "anthropic_api_key" "${PROD_ANTHROPIC_API_KEY}" "prod" || echo "  ⚠ Skipped prod/anthropic_api_key (not set)"

# Staging
generate_secret "jwt_secret" "${STAGING_JWT_SECRET}" "staging"
generate_secret "db_password" "${STAGING_DB_PASSWORD}" "staging"
generate_secret "smtp_password" "${STAGING_SMTP_PASSWORD}" "staging"
generate_secret "medical_document_encryption_key" "${STAGING_MEDICAL_ENCRYPTION_KEY}" "staging"
[ -n "${STAGING_ANTHROPIC_API_KEY}" ] && generate_secret "anthropic_api_key" "${STAGING_ANTHROPIC_API_KEY}" "staging" || echo "  ⚠ Skipped staging/anthropic_api_key (not set)"

# Development
generate_secret "jwt_secret" "${DEV_JWT_SECRET}" "dev"
generate_secret "db_password" "${DEV_DB_PASSWORD}" "dev"
generate_secret "smtp_password" "${DEV_SMTP_PASSWORD}" "dev"
generate_secret "medical_document_encryption_key" "${DEV_MEDICAL_ENCRYPTION_KEY}" "dev"
[ -n "${DEV_ANTHROPIC_API_KEY}" ] && generate_secret "anthropic_api_key" "${DEV_ANTHROPIC_API_KEY}" "dev" || echo "  ⚠ Skipped dev/anthropic_api_key (not set)"

echo
echo "✅ Vault bootstrap complete."
echo "   Copy these into /opt/riskuw/.env (and never commit them):"
echo "   $(cat "$STATE_DIR/approle.env" | sed 's/^/   /')"
echo "   The app then authenticates as role 'riskuw-app' and may read"
echo "   only secret/riskuw/* — nothing else."