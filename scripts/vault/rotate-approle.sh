#!/bin/bash
# rotate-approle.sh — rotate the AppRole secret used by the application.
#
# Issues a BRAND-NEW secret_id for role 'riskuw-app', writes it to
# $STATE_DIR/approle.env, and (by default) destroys the previous secret_ids
# so a leaked/old secret can no longer authenticate.
#
# Usage:
#   make vault-rotate
#   VAULT_ROOT_TOKEN=<token> ./scripts/vault/rotate-approle.sh
set -euo pipefail

export VAULT_ADDR="${VAULT_ADDR:-http://vault:8200}"
STATE_DIR="${STATE_DIR:-/vault/file}"
ROLE="riskuw-app"
KEEP_OLD="${KEEP_OLD:-false}"   # "true" → generate new secret but keep old ones

# ── Root token (same resolution as bootstrap.sh) ──────────────────────────────
if [ -f "$STATE_DIR/root-token" ]; then
  export VAULT_TOKEN="$(cat "$STATE_DIR/root-token")"
elif [ -n "${VAULT_ROOT_TOKEN:-}" ]; then
  export VAULT_TOKEN="$VAULT_ROOT_TOKEN"
else
  echo "ERROR: no root token found. Run via 'make vault-bootstrap' first, or" >&2
  echo "pass VAULT_ROOT_TOKEN." >&2
  exit 1
fi

# Ensure we target an unsealed, reachable Vault.
vault status -format=json | grep -q '"sealed":false' \
  || { echo "ERROR: Vault is sealed or unreachable at $VAULT_ADDR" >&2; exit 1; }

# ── Issue a new secret_id ─────────────────────────────────────────────────────
NEW_SECRET_ID="$(vault write -f -field=secret_id "auth/approle/role/${ROLE}/secret-id")"
echo "Issued new secret_id for role '$ROLE'."

# ── Destroy old secret_ids (accessors) unless KEEP_OLD=true ───────────────────
if [ "$KEEP_OLD" != "true" ]; then
  OLD_ACCESSORS="$(vault list "auth/approle/role/${ROLE}/secret-id")"
  if [ -n "$OLD_ACCESSORS" ]; then
    for acc in $OLD_ACCESSORS; do
      vault write "auth/approle/role/${ROLE}/secret-id-accessor/destroy" accessor="$acc"
      echo "  destroyed old secret accessor: $acc"
    done
  fi
fi

# ── Persist the new credential for the operator ───────────────────────────────
ROLE_ID="$(vault read -field=role_id "auth/approle/role/${ROLE}/role-id")"
: > "$STATE_DIR/approle.env"
printf 'VAULT_ROLE_ID=%s\n'   "$ROLE_ID"        >> "$STATE_DIR/approle.env"
printf 'VAULT_SECRET_ID=%s\n' "$NEW_SECRET_ID"  >> "$STATE_DIR/approle.env"
chmod 600 "$STATE_DIR/approle.env"

echo
echo "✅ Rotation complete."
echo "   New VAULT_SECRET_ID written to $STATE_DIR/approle.env"
echo
echo "   Next steps (manual):"
echo "   1) docker compose exec vault cat /vault/file/approle.env"
echo "   2) sed -i \"s|^VAULT_SECRET_ID=.*|VAULT_SECRET_ID=$NEW_SECRET_ID|\" /opt/riskuw/.env"
echo "   3) docker compose restart fastapi worker"