# Runbook: High Product Extraction Failure Rate

## Alert
- **Name**: `riskuw-extraction-failure-rate`
- **Severity**: Critical
- **Condition**: `sum(rate(product_extractions_total{status="failed"}[5m])) / sum(rate(product_extractions_total[5m])) > 0.1`

## Impact
- Users cannot extract product config from documents
- Underwriting pipeline blocked
- Manual fallback required (time-consuming)

## Diagnosis
1. Check extraction failure rate:
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=sum(rate(product_extractions_total{status="failed"}[5m])) / sum(rate(product_extractions_total[5m]))'
   ```

2. Check extraction latency (p99):
   ```bash
   curl -s 'http://localhost:9091/api/v1/query?query=histogram_quantile(0.99, sum(rate(product_extraction_duration_seconds_bucket[5m])) by (le)) * 1000'
   ```

3. Check FastAPI logs for extraction errors:
   ```bash
   docker logs riskuw_fastapi --tail 200 | grep -i "extraction\|product.*extract" | grep -i "error\|fail\|exception"
   ```

4. Check Ollama health:
   ```bash
   curl -s http://dnb_ollama:11434/api/tags
   curl -s -X POST http://dnb_ollama:11434/api/generate -d '{"model":"qwen2.5:7b-instruct","prompt":"test","stream":false}'
   ```

5. Check document processing queue:
   ```bash
   curl -s http://localhost:8001/metrics | grep job_queue
   ```

## Resolution

### If Ollama model issues (hallucination, format errors, timeout):
1. Check Ollama logs:
   ```bash
   docker logs dnb_ollama --tail 100
   ```
2. Verify model is loaded:
   ```bash
   curl -s http://dnb_ollama:11434/api/show -d '{"name":"qwen2.5:7b-instruct"}'
   ```
3. Restart Ollama if stuck:
   ```bash
   docker compose -f /home/vsch/dnb/docker-compose.yml restart ollama
   ```

### If document format issues (PDF parsing, OCR, corrupted files):
1. Check file type validation in extraction service
2. Add fallback for unsupported formats
3. Check medical_documents volume for disk space:
   ```bash
   df -h /opt/riskuw/var/medical_documents
   ```

### If prompt/template issues:
1. Check extraction prompt in `services/extraction/prompts.py`
2. Test with known good document
3. Rollback prompt changes if recent deploy

### If worker queue backed up:
1. Check worker status:
   ```bash
   docker logs riskuw_worker --tail 50
   ```
2. Scale workers if needed:
   ```bash
   docker compose up -d --scale worker=2 worker
   ```

## Verification
- Extraction success rate > 99% for 10 min
- p99 extraction latency < 30s
- Test extraction with sample document

## Escalation
- If > 50% failure for 10 min: Page on-call
- If Ollama hardware: Escalate to ML/Infra
- If prompt regression: Escalate to ML team

## Related Dashboards
- [RiskUW Product Extraction](http://localhost:3004/d/riskuw-extraction)
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo) - Extraction panel
- [RiskUW Worker & Queue](http://localhost:3004/d/riskuw-worker)

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team / ML Team
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19