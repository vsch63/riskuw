# Runbook: Job Queue Backlog

## Alert
- **Name**: `riskuw-job-queue-backlog`
- **Severity**: Warning (escalates to Critical if > 1000)
- **Condition**: `job_queue_pending_jobs > 100`

## Impact
- Delayed underwriting evaluations
- Delayed product extractions
- Delayed email notifications
- User-facing delays in case processing

## Diagnosis
1. Check queue depth:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=job_queue_pending_jobs'
   ```

2. Check processing rate:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=rate(job_queue_jobs_processed_total[5m])'
   ```

3. Check worker count:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=job_queue_processing_jobs'
   ```

4. Check worker heartbeat:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=job_queue_worker_last_heartbeat_timestamp'
   ```

5. Check worker logs:
   ```bash
   docker logs riskuw_worker --tail 100
   ```

6. Check Redis queue directly:
   ```bash
   docker exec riskuw_redis redis-cli LRANGE riskuw:job_queue 0 -1
   ```

## Resolution

### If workers crashed or unhealthy:
1. Check worker container status:
   ```bash
   docker ps -f name=riskuw_worker
   ```
2. Restart worker:
   ```bash
   docker compose restart worker
   ```

### If workers saturated (processing but can't keep up):
1. Check job duration:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=histogram_quantile(0.99, sum(rate(job_queue_job_duration_seconds_bucket[5m])) by (le)) * 1000'
   ```
2. Scale workers:
   ```bash
   docker compose up -d --scale worker=3 worker
   ```

### If jobs failing repeatedly (retry exhaustion):
1. Check failed job logs:
   ```bash
   docker logs riskuw_worker --tail 200 | grep -i "failed\|error" | head -20
   ```
2. Check dead letter queue in Redis:
   ```bash
   docker exec riskuw_redis redis-cli LRANGE riskuw:job_queue:dead 0 -1
   ```
3. Fix root cause (see other runbooks)

### If Redis memory pressure:
1. Check Redis memory:
   ```bash
   docker exec riskuw_redis redis-cli INFO memory
   ```
2. Check maxmemory policy:
   ```bash
   docker exec riskuw_redis redis-cli CONFIG GET maxmemory-policy
   ```

### If specific job type blocking queue:
1. Identify job type from logs
2. Consider priority queue or separate worker pool

## Verification
- Queue depth < 50 for 10 min
- Processing rate > arrival rate
- Worker heartbeat current (< 60s ago)

## Escalation
- If > 1000 jobs for 15 min: Page on-call
- If workers won't start: Escalate to infra
- If job failures cascading: Escalate to platform team

## Related Dashboards
- [RiskUW Worker & Queue](http://localhost:3004/d/riskuw-worker)
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo) - Active Workers panel

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19