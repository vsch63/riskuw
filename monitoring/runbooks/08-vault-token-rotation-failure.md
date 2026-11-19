# Runbook: Vault AppRole Token Rotation Failure

## Alert
- **Name**: `riskuw-vault-rotation-failure`
- **Severity**: Critical
- **Condition**: `vault_approle_token_age_seconds > 86400` OR `vault_token_renewal_failed_total > 0`

## Impact
- Application loses access to Vault secrets
- Database credentials expire
- API keys, encryption keys unavailable
- Complete platform outage within token TTL

## Diagnosis
1. Check vault-rotation container logs:
   ```bash
   docker logs riskuw_vault_rotation --tail 100
   ```

2. Check Vault token status:
   ```bash
   docker exec riskuw_vault vault token lookup
   ```

3. Check AppRole auth:
   ```bash
   docker exec riskuw_vault vault write auth/approle/login role_id=$VAULT_ROLE_ID secret_id=$VAULT_SECRET_ID
   ```

4. Check FastAPI Vault connectivity:
   ```bash
   docker logs riskuw_fastapi --tail 50 | grep -i "vault\|secret"
   ```

5. Check token age metric:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=vault_approle_token_age_seconds'
   ```

## Resolution

### If rotation script failed:
1. Check error in logs
2. Manually rotate:
   ```bash
   docker compose run --rm vault-rotation python3 /app/scripts/vault/rotate_approle.py --show-secret
   ```

### If Vault unreachable:
1. Check Vault status:
   ```bash
   docker exec riskuw_vault vault status
   ```
2. Check Vault logs:
   ```bash
   docker logs riskuw_vault --tail 100
   ```
3. Restart Vault if sealed:
   ```bash
   docker compose restart vault
   # Then unseal and run vault-init
   ```

### If AppRole credentials invalid:
1. Verify VAULT_ROLE_ID and VAULT_SECRET_ID in .env
2. Re-create AppRole if needed:
   ```bash
   docker compose run --rm vault-init
   ```

### If token TTL too short:
1. Check Vault token config:
   ```bash
   docker exec riskuw_vault vault read auth/approle/role/riskuw
   ```
2. Increase token_max_ttl if needed (requires Vault admin)

### Emergency: Restart all services with new token:
1. Get new token:
   ```bash
   docker compose run --rm vault-rotation python3 /app/scripts/vault/rotate_approle.py --show-secret
   ```
2. Update .env with new VAULT_TOKEN
3. Restart all RiskUW services:
   ```bash
   docker compose restart fastapi worker vault-rotation
   ```

## Verification
- Vault token age < 24 hours
- FastAPI can read secrets from Vault
- Database connections work
- No "permission denied" in logs

## Escalation
- If unresolved in 5 min: Page on-call (impending outage)
- If Vault cluster down: Escalate to security/infra
- If AppRole corrupted: Escalate to security team

## Related Dashboards
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo) - Availability panel
- Vault UI: http://localhost:8200

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team / Security Team
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19