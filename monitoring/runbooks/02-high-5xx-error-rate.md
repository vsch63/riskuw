# Runbook: High 5xx Error Rate

## Alert
- **Name**: `riskuw-5xx-rate`
- **Severity**: Critical
- **Condition**: `sum(rate(http_requests_total{job="riskuw-api",status=~"5.."}[5m])) / sum(rate(http_requests_total{job="riskuw-api"}[5m])) > 0.05`

## Impact
- Server errors affecting user requests
- Underwriting evaluations failing
- Product extraction failing
- Data integrity risk if writes failing

## Diagnosis
1. Check current 5xx rate:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=sum(rate(http_requests_total{job="riskuw-api",status=~"5.."}[5m])) / sum(rate(http_requests_total{job="riskuw-api"}[5m]))'
   ```

2. Check which endpoints returning 5xx:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=sum(rate(http_requests_total{job="riskuw-api",status=~"5.."}[5m])) by (path,method)'
   ```

3. Check FastAPI logs for errors:
   ```bash
   docker logs riskuw_fastapi --tail 100 | grep -i "error\|exception\|traceback"
   ```

4. Check database connectivity:
   ```bash
   docker exec riskuw_postgres pg_isready -U uw_user -d uw_platform
   ```

5. Check Redis connectivity:
   ```bash
   docker exec riskuw_redis redis-cli ping
   ```

6. Check Ollama connectivity:
   ```bash
   curl -s http://dnb_ollama:11434/api/tags
   ```

## Resolution

### If database errors (connection pool, deadlocks, timeouts):
1. Check PostgreSQL logs:
   ```bash
   docker logs riskuw_postgres --tail 100
   ```
2. Check connection pool settings in `config.py`
3. Restart FastAPI to reset pools:
   ```bash
   docker compose restart fastapi
   ```

### If Redis errors (queue, cache, sessions):
1. Check Redis memory:
   ```bash
   docker exec riskuw_redis redis-cli INFO memory
   ```
2. Check for blocked clients:
   ```bash
   docker exec riskuw_redis redis-cli CLIENT LIST
   ```
3. Restart Redis if needed:
   ```bash
   docker compose restart redis
   ```

### If Ollama errors (model loading, OOM, timeout):
1. Check Ollama logs:
   ```bash
   docker logs dnb_ollama --tail 100
   ```
2. Check GPU memory:
   ```bash
   nvidia-smi
   ```
3. Restart Ollama:
   ```bash
   docker compose -f /home/vsch/dnb/docker-compose.yml restart ollama
   ```

### If application code errors (unhandled exceptions):
1. Check Sentry/Logs for stack traces
2. Identify the specific endpoint and error type
3. Hotfix or rollback deployment

## Verification
- 5xx rate drops below 1% for 5 consecutive minutes
- All health endpoints return 200: `/health`, `/api/health`
- Key user flows work: product extraction, evaluation, case creation

## Escalation
- If unresolved in 10 min: Page on-call engineer
- If data corruption suspected: Escalate to data team immediately
- If security-related (500 on auth): Escalate to security team

## Related Dashboards
- [RiskUW API Health](http://localhost:3004/d/riskuw-api-health)
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo)
- [RiskUW Database](http://localhost:3004/d/riskuw-database)

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19