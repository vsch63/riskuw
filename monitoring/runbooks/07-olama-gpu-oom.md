# Runbook: Ollama GPU OOM / Model Unavailable

## Alert
- **Name**: `riskuw-olama-gpu-oom`
- **Severity**: Critical
- **Condition**: `up{job="ollama"} == 0` OR `nvidia_gpu_memory_used_bytes / nvidia_gpu_memory_total_bytes > 0.95`

## Impact
- All AI extraction fails
- Underwriting evaluation fails (uses AI)
- Product extraction pipeline down
- Complete AI feature outage

## Diagnosis
1. Check Ollama container status:
   ```bash
   docker ps -f name=dnb_ollama
   ```

2. Check Ollama logs:
   ```bash
   docker logs dnb_ollama --tail 100
   ```

3. Check GPU memory:
   ```bash
   nvidia-smi
   ```

4. Check if model loaded:
   ```bash
   curl -s http://dnb_ollama:11434/api/tags
   ```

5. Test inference:
   ```bash
   curl -s -X POST http://dnb_ollama:11434/api/generate -d '{"model":"qwen2.5:7b-instruct","prompt":"test","stream":false}'
   ```

## Resolution

### If Ollama container crashed:
1. Check exit code:
   ```bash
   docker inspect dnb_ollama --format '{{.State.ExitCode}}'
   ```
2. Restart Ollama:
   ```bash
   docker compose -f /home/vsch/dnb/docker-compose.yml restart ollama
   ```

### If GPU OOM (out of memory):
1. Check what's using GPU:
   ```bash
   nvidia-smi
   ```
2. Reduce parallel requests:
   ```bash
   # In dnb docker-compose.yml: OLLAMA_NUM_PARALLEL=1
   docker compose -f /home/vsch/dnb/docker-compose.yml restart ollama
   ```
3. Use smaller model (fallback):
   ```bash
   # In RiskUW .env: OLLAMA_MODEL=qwen2.5:3b-instruct
   docker compose restart fastapi worker
   ```

### If model not loaded / pulled:
1. Pull model:
   ```bash
   docker exec dnb_ollama ollama pull qwen2.5:7b-instruct
   ```
2. Verify:
   ```bash
   curl -s http://dnb_ollama:11434/api/tags | jq '.models[] | select(.name=="qwen2.5:7b-instruct")'
   ```

### If GPU driver/container issues:
1. Check NVIDIA container toolkit:
   ```bash
   docker run --rm --gpus all nvidia/cuda:12.2-base nvidia-smi
   ```
2. Recreate Ollama container with GPU:
   ```bash
   docker compose -f /home/vsch/dnb/docker-compose.yml up -d --force-recreate ollama
   ```

## Verification
- Ollama container healthy
- Model responds to inference test
- GPU memory < 90%
- RiskUW extraction works end-to-end

## Escalation
- If GPU hardware failure: Escalate to infra immediately
- If driver issues: Escalate to infra
- If recurring OOM: Escalate to ML team for model optimization

## Related Dashboards
- [RiskUW Product Extraction](http://localhost:3004/d/riskuw-extraction)
- [RiskUW SLO Dashboard](http://localhost:3004/d/riskuw-slo) - Extraction panel

## Runbook Metadata
- **Created**: 2026-11-19
- **Owner**: Platform Team / ML Team / Infra
- **Review Cycle**: Quarterly
- **Last Tested**: 2026-11-19