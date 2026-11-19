# Runbook: Database Connection Exhaustion

## Alert
- **Name**: `riskuw-db-connection-exhaustion`
- **Severity**: Critical
- **Condition**: `pg_stat_database_numbackends / pg_settings_max_connections > 0.85`

## Impact
- New requests fail with "too many connections"
- Application becomes unavailable
- Health checks fail
- All database-dependent features down

## Diagnosis
1. Check connection usage:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=pg_stat_database_numbackends{datname="uw_platform"} / pg_settings_max_connections * 100'
   ```

2. Check active connections by state:
   ```bash
   docker exec riskuw_postgres psql -U uw_user -d uw_platform -c "SELECT state, count(*) FROM pg_stat_activity WHERE datname = 'uw_platform' GROUP BY state;"
   ```

3. Check for idle in transaction:
   ```bash
   docker exec riskuw_postgres psql -U uw_user -d uw_platform -c "SELECT pid, now() - state_change AS idle_time, query FROM pg_stat_activity WHERE state = 'idle in transaction' AND now() - state_change > interval '30 seconds';"
   ```

4. Check FastAPI pool settings:
   ```bash
   grep -r "pool" /opt/riskuw/backend/config.py
   ```

## Resolution

### If idle connections not being returned to pool:
1. Check for long-running transactions in code
2. Restart FastAPI to reset pools:
   ```bash
   docker compose restart fastapi
   ```

### If connection leak (connections not closed):
1. Check for missing `await session.close()` or context manager usage
2. Review recent code changes for DB session handling
3. Check SQLAlchemy pool configuration

### If legitimate high load:
1. Increase `max_connections` in PostgreSQL:
   ```bash
   # Edit postgresql.conf or use ALTER SYSTEM
   docker exec riskuw_postgres psql -U uw_user -d uw_platform -c "ALTER SYSTEM SET max_connections = 200;"
   docker compose restart postgres
   ```
2. Increase FastAPI pool size:
   ```bash
   # In config.py or .env: DB_POOL_SIZE=20 DB_MAX_OVERFLOW=30
   docker compose restart fastapi
   ```

### If PgBouncer not configured (recommended for production):
1. Deploy PgBouncer in front of PostgreSQL
2. Configure connection pooling at proxy level

## Verification
- Connection usage < 70%
- No "too many connections" errors in logs
- Health check passes

## Escalation
- If unresolved in 5 min: Page on-call (production down)
- If recurring: Escalate to DBA for architecture review

## Related Dashboards
- [RiskUW Database](http://localhost:3004/d/riskuw-database)
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo) - Availability panel

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team / DBA
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19