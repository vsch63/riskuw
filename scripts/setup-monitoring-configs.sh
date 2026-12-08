#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Setup monitoring configs for RiskUW on target server
# Run this ON THE SERVER (156.67.103.73) as root or with sudo
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

CONFIG_DIR="/etc/riskuw/monitoring"

echo "📁 Creating monitoring config directories at $CONFIG_DIR..."
mkdir -p "$CONFIG_DIR"/{prometheus,loki,promtail,tempo,grafana/provisioning/{datasources,dashboards,alerting}}

echo "📝 Writing Prometheus config..."
cat > "$CONFIG_DIR/prometheus/prometheus.yml" <<'EOF'
# ─────────────────────────────────────────────────────────────────────────────
# RiskUW — Prometheus scrape config
# ─────────────────────────────────────────────────────────────────────────────

global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: "riskuw-api"
    metrics_path: /metrics
    static_configs:
      - targets: ["fastapi:8000"]
        labels:
          service: riskuw-api
EOF

echo "📝 Writing Loki config..."
cat > "$CONFIG_DIR/loki/config.yml" <<'EOF'
auth_enabled: false
server:
  http_listen_port: 3100
  grpc_listen_port: 9096
common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    instance_addr: 127.0.0.1
    kvstore:
      store: inmemory
schema_config:
  configs:
    - from: 2024-01-01
      store: boltdb-shipper
      object_store: filesystem
      schema: v11
      index:
        prefix: index_
        period: 24h
limits_config:
  reject_old_samples: true
  reject_old_samples_max_age: 168h
  ingestion_rate_mb: 10
  ingestion_burst_size_mb: 20
EOF

echo "📝 Writing Promtail config..."
cat > "$CONFIG_DIR/promtail/config.yml" <<'EOF'
server:
  http_listen_port: 9080
  grpc_listen_port: 0

positions:
  filename: /tmp/positions.yaml

clients:
  - url: http://loki:3100/loki/api/v1/push

scrape_configs:
  - job_name: riskuw-fastapi
    static_configs:
      - targets:
          - localhost
        labels:
          job: riskuw-fastapi
          service: riskuw-fastapi
          __path__: /app/logs/*.log

  - job_name: riskuw-worker
    static_configs:
      - targets:
          - localhost
        labels:
          job: riskuw-worker
          service: riskuw-worker
          __path__: /app/worker_logs/*.log
EOF

echo "📝 Writing Tempo config..."
cat > "$CONFIG_DIR/tempo/config.yml" <<'EOF'
server:
  http_listen_port: 3200
  grpc_listen_port: 4319

distributor:
  receivers:
    otlp:
      protocols:
        http:
          endpoint: 0.0.0.0:4318
        grpc:
          endpoint: 0.0.0.0:4319

ingester:
  trace_idle_period: 10s
  max_block_bytes: 1_000_000
  max_block_duration: 5m

compactor:
  compaction:
    block_retention: 1h

storage:
  trace:
    backend: local
    local:
      path: /var/tempo
    pool:
      max_workers: 100
      queue_depth: 10000
EOF

echo "📝 Writing Grafana datasources..."
cat > "$CONFIG_DIR/grafana/provisioning/datasources/datasources.yml" <<'EOF'
apiVersion: 1

datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: false

  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
    editable: false

  - name: Tempo
    type: tempo
    access: proxy
    url: http://tempo:3200
    editable: false
EOF

echo "📝 Writing Grafana dashboards config..."
cat > "$CONFIG_DIR/grafana/provisioning/dashboards/dashboards.yml" <<'EOF'
apiVersion: 1

providers:
  - name: 'RiskUW Dashboards'
    orgId: 1
    folder: 'RiskUW'
    type: file
    disableDeletion: false
    updateIntervalSeconds: 10
    allowUiUpdates: true
    options:
      path: /etc/grafana/provisioning/dashboards/riskuw
EOF

echo "✅ Monitoring configs created at $CONFIG_DIR"
echo ""
echo "📋 Next steps:"
echo "  1. Copy .env.production-156 to /opt/riskuw/.env on the server"
echo "  2. Edit /opt/riskuw/.env and fill in real values for:"
echo "     - SMTP_PASSWORD (Gmail app password)"
echo "     - ANTHROPIC_API_KEY"
echo "  3. Run: docker compose run --rm vault-init"
echo "  4. Copy VAULT_ROLE_ID and VAULT_SECRET_ID from output to .env"
echo "  5. Run: docker compose up -d"