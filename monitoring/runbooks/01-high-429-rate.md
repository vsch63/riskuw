# Runbook: High 429 (Rate Limit) Burst

## Alert
- **Name**: `riskuw-429-burst`
- **Severity**: Critical
- **Condition**: `sum(rate(http_requests_total{job="riskuw-api",status="429"}[5m])) > 10`

## Impact
- Users experiencing rate limiting - cannot submit applications, extract products, or evaluate
- May indicate upstream service (Ollama, Vault, external API) is overloaded
- Could be a DDoS attack or misbehaving client

## Diagnosis
1. Check current 429 rate:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=sum(rate(http_requests_total{job="riskuw-api",status="429"}[5m]))'
   ```

2. Check which endpoint is returning 429:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=sum(rate(http_requests_total{job="riskuw-api",status="429"}[5m])) by (path)'
   ```

3. Check Ollama health (common cause):
   ```bash
   curl -s http://dnb_ollama:11434/api/tags
   ```

4. Check Vault token status:
   ```bash
   docker logs riskuw_vault_rotation --tail 50
   ```

5. Check if rate limiter config changed:
   ```bash
   grep -r "RATE_LIMIT" /opt/riskuw/backend/config.py
   ```

## Resolution

### If Ollama is overloaded:
1. Check Ollama container resources:
   ```bash
   docker stats dnb_ollama
   ```
2. If memory/CPU high, restart Ollama:
   ```bash
   docker compose -f /home/vsch/dnb/docker-compose.yml restart ollama
   ```
3. Consider increasing `OLLAMA_NUM_PARALLEL` or `OLLAMA_MAX_LOADED_MODELS`

### If Vault token expired:
1. Check vault-rotation logs:
   ```bash
   docker logs riskuw_vault_rotation --tail 100
   ```
2. Manually trigger rotation:
   ```bash
   docker compose run --rm vault-rotation python3 /app/scripts/vault/rotate_approle.py --show-secret
   ```

### If rate limiter misconfigured:
1. Check `RATE_LIMIT_REQUESTS` and `RATE_LIMIT_WINDOW` in .env
2. Adjust if too restrictive for legitimate traffic

### If DDoS/malicious traffic:
1. Check access logs for suspicious IPs:
   ```bash
   docker logs riskuw_fastapi | grep "429" | awk '{print $1}' | sort | uniq -c | sort -rn | head -20
   ```
2. Block at nginx/WAF level (outside RiskUW stack)

## Verification
- 429 rate drops below 1/min for 5 consecutive minutes
- Successful requests (2xx) return to normal levels
- No user complaints in support channels

## Escalation
- If unresolved in 15 min: Page on-call engineer
- If Ollama hardware issue: Escalate to infra team for GPU/node check
- If Vault cluster issue: Escalate to security team

## Related Dashboards
- [RiskUW API Health](http://localhost:3004/d/riskuw-api-health)
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo)

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19