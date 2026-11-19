# Runbook: High p99 Latency

## Alert
- **Name**: `riskuw-p99-latency`
- **Severity**: Warning (escalates to Critical if > 2s)
- **Condition**: `histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{job="riskuw-api"}[5m])) by (le)) > 0.5`

## Impact
- Slow response times for users
- Timeouts in downstream consumers
- SLA breach risk (500ms p99 target)
- Poor user experience

## Diagnosis
1. Check current p99:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{job="riskuw-api"}[5m])) by (le)) * 1000'
   ```

2. Check which endpoints are slow:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{job="riskuw-api"}[5m])) by (le,path)) * 1000'
   ```

3. Check database query latency:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=histogram_quantile(0.99, sum(rate(pg_query_duration_seconds_bucket[5m])) by (le)) * 1000'
   ```

4. Check Ollama inference latency:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=histogram_quantile(0.99, sum(rate(ollama_inference_duration_seconds_bucket[5m])) by (le)) * 1000'
   ```

5. Check system resources:
   ```bash
   docker stats riskuw_fastapi riskuw_postgres dnb_ollama
   ```

## Resolution

### If database queries slow:
1. Check for long-running queries:
   ```bash
   docker exec riskuw_postgres psql -U uw_user -d uw_platform -c "SELECT pid, now() - pg_stat_activity.query_start AS duration, query FROM pg_stat_activity WHERE state = 'active' AND now() - pg_stat_activity.query_start > interval '5 seconds';"
   ```
2. Check for missing indexes:
   ```bash
   docker exec riskuw_postgres psql -U uw_user -d uw_platform -c "SELECT * FROM pg_stat_user_tables WHERE seq_scan > idx_scan AND n_live_tup > 1000;"
   ```
3. Run ANALYZE/VACUUM if needed

### If Ollama inference slow:
1. Check GPU utilization:
   ```bash
   nvidia-smi
   ```
2. Check if model is swapped to CPU (VRAM full)
3. Reduce `OLLAMA_NUM_PARALLEL` or use smaller model
4. Restart Ollama to clear stuck requests

### If FastAPI worker saturation:
1. Check worker count and queue:
   ```bash
   curl -s http://localhost:8001/metrics | grep job_queue
   ```
2. Scale up workers:
   ```bash
   # Edit docker-compose.yml: --workers 4
   docker compose up -d --scale fastapi=2 fastapi
   ```

### If network/GC pauses:
1. Check Go/Python GC metrics in Prometheus
2. Increase container memory limits if OOM killing

## Verification
- p99 drops below 500ms for 10 consecutive minutes
- p95 below 300ms
- No user-reported timeouts

## Escalation
- If > 2s p99 for 15 min: Page on-call
- If database: Escalate to DBA
- If Ollama: Escalate to ML/Infra team

## Related Dashboards
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo) - Latency panels
- [RiskUW API Health](http://localhost:3004/d/riskuw-api-health)

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19