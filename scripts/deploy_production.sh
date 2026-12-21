#!/bin/bash
# Production deployment script for riskuw.online
# Run this on the production server as root
#
# This script:
# 1. Updates nginx config to proxy to frontend container (port 3002)
# 2. Applies the correct API routing with /api prefix
# 3. Reloads nginx to serve the React SPA

set -e

echo "=========================================="
echo "Production Deployment for riskuw.online"
echo "=========================================="

# Check if running as root
if [ "$(id -u)" -ne 0 ]; then
   echo "ERROR: This script must be run as root" >&2
   exit 1
fi

# Backup existing nginx config
echo "[1/4] Backing up existing nginx config..."
if [ -f /etc/nginx/sites-enabled/riskuw.conf ]; then
    cp /etc/nginx/sites-enabled/riskuw.conf /etc/nginx/sites-enabled/riskuw.conf.bak
    echo "   → Backed up to riskuw.conf.bak"
fi

# Remove conflicting default server
if [ -L /etc/nginx/sites-enabled/default ]; then
    rm /etc/nginx/sites-enabled/default
    echo "   → Removed default server config"
fi

# Remove old riskuw.conf if it exists (could be symlink or regular file)
if [ -e /etc/nginx/sites-enabled/riskuw.conf ]; then
    rm /etc/nginx/sites-enabled/riskuw.conf
    echo "   → Removed old riskuw.conf"
fi

# Create nginx configuration that proxies to Docker frontend
echo "[2/4] Installing nginx configuration..."
cat > /etc/nginx/sites-available/riskuw << 'EOF'
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name riskuw.online www.riskuw.online;

    # Proxy to frontend container on port 3002
    location / {
        proxy_pass          http://127.0.0.1:3002;
        proxy_http_version  1.1;
        proxy_set_header    Upgrade           $http_upgrade;
        proxy_set_header    Connection        "upgrade";
        proxy_set_header    Host              $host;
        proxy_set_header    X-Real-IP         $remote_addr;
        proxy_set_header    X-Forwarded-For   $http_add_x_forwarded_for;
        proxy_set_header    X-Forwarded-Proto $scheme;
        proxy_read_timeout  120s;
        proxy_send_timeout  120s;
        proxy_buffering     off;
    }

    # API proxy - matches the VITE_API_BASE: "" change
    location ^~ /api/ {
        proxy_pass          http://127.0.0.1:8000;
        proxy_http_version  1.1;
        proxy_set_header    Host              $host;
        proxy_set_header    X-Real-IP         $remote_addr;
        proxy_set_header    X-Forwarded-For   $http_add_x_forwarded_for;
        client_max_body_size 500M;
    }

    access_log /var/log/nginx/riskuw_access.log;
    error_log  /var/log/nginx/riskuw_error.log;
}
EOF

# Enable the configuration
ln -sf /etc/nginx/sites-available/riskuw /etc/nginx/sites-enabled/riskuw

echo "[3/4] Testing nginx configuration..."
nginx -t

echo "[4/4] Reloading nginx..."
nginx -s reload

echo "=========================================="
echo "Deployment Complete"
echo "=========================================="
echo ""
echo "Verify deployment:"
echo "  curl -I http://localhost"
echo "  curl http://localhost | head -10"
echo ""
echo "Expected: Should return React app HTML, not default nginx page"