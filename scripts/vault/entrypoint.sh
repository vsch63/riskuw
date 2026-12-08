#!/bin/sh
# Vault entrypoint — production server mode: init + auto-unseal + serve.
#
# Security note: this auto-unseals from a stored unseal key, which is the
# pragmatic single-node tradeoff. For HA / compliance review (SOC2), offload
# auto-unseal to a cloud KMS (seal "awskms" { ... }) so the key is never on
# the same host as the storage. See vault-config.hcl comment.
set -e

export VAULT_ADDR="${VAULT_ADDR:-http://127.0.0.1:8200}"
STATE_DIR=/vault/data

# Start the server, then wait for the API to come up.
vault server -config=/vault/scripts/config.hcl &
VAULT_PID=$!

for _ in $(seq 1 30); do
  vault status >/dev/null 2>&1 && break
  sleep 1
done

# First boot: initialize with 1 unseal key (threshold 1).
# Both the unseal key and the root token are stored on the data volume —
# the root token is consumed once by scripts/vault/bootstrap.sh.
if vault status -format=json 2>/dev/null | grep -q '"initialized": false'; then
  echo ">> Vault not initialized — first-boot init"
  vault operator init -key-shares=1 -key-threshold=1 </dev/null > "$STATE_DIR/vault-init.out"
  grep 'Unseal Key 1:' "$STATE_DIR/vault-init.out" | awk '{print $NF}' > "$STATE_DIR/unseal-key"
  grep 'Initial Root Token:' "$STATE_DIR/vault-init.out" | awk '{print $NF}' > "$STATE_DIR/root-token"
  chmod 600 "$STATE_DIR/unseal-key" "$STATE_DIR/root-token"
fi

# Unseal on every boot (restarts reseal the node).
UNSEAL_KEY="${VAULT_UNSEAL_KEY:-$(cat "$STATE_DIR/unseal-key" 2>/dev/null || echo '')}"
if [ -n "$UNSEAL_KEY" ] && vault status -format=json 2>/dev/null | grep -qE '"sealed":\s*true'; then
  echo ">> Unsealing Vault"
  vault operator unseal "$UNSEAL_KEY" >/dev/null
fi

wait "$VAULT_PID"
