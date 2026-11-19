#!/bin/bash
# Entrypoint script to fix log directory permissions before starting the app

# Fix log directory ownership for appuser
chown -R appuser:appuser /app/logs 2>/dev/null || true
chown -R appuser:appuser /app/worker_logs 2>/dev/null || true

# Execute the main command as appuser
exec gosu appuser "$@"
