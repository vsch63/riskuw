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
if ! vault status -format=json 2>/dev/null | grep -q '"sealed":false'; then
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

echo
echo "✅ Vault bootstrap complete."
echo "   Copy these into /opt/riskuw/.env (and never commit them):"
echo "   $(cat "$STATE_DIR/approle.env" | sed 's/^/   /')"
echo "   The app then authenticates as role 'riskuw-app' and may read"
echo "   only secret/riskuw/* — nothing else."