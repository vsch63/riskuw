#!/bin/bash
# RiskUW SBOM Generation Script
# Generates SPDX and CycloneDX SBOMs for container images

set -euo pipefail

BACKEND_IMAGE="${1:-ghcr.io/org/riskuw-backend:latest}"
FRONTEND_IMAGE="${2:-ghcr.io/org/riskuw-frontend:latest}"
OUTPUT_DIR="${3:-.}"

echo "🔍 Generating SBOMs for RiskUW images"
echo "Backend:  $BACKEND_IMAGE"
echo "Frontend: $FRONTEND_IMAGE"
echo "Output:   $OUTPUT_DIR"

# Check if syft is installed
if ! command -v syft &> /dev/null; then
  echo "📦 Installing Syft..."
  curl -sSfL https://raw.githubusercontent.com/anchore/syft/main/install.sh | sh -s -- -b /usr/local/bin
fi

# Create output directory
mkdir -p "$OUTPUT_DIR"

# Generate SBOMs for Backend
echo "📋 Generating Backend SBOMs..."
syft packages "$BACKEND_IMAGE" -o spdx-json="$OUTPUT_DIR/sbom-backend.spdx.json"
syft packages "$BACKEND_IMAGE" -o cyclonedx-json="$OUTPUT_DIR/sbom-backend.cdx.json"
syft packages "$BACKEND_IMAGE" -o table="$OUTPUT_DIR/sbom-backend.txt"

# Generate SBOMs for Frontend
echo "📋 Generating Frontend SBOMs..."
syft packages "$FRONTEND_IMAGE" -o spdx-json="$OUTPUT_DIR/sbom-frontend.spdx.json"
syft packages "$FRONTEND_IMAGE" -o cyclonedx-json="$OUTPUT_DIR/sbom-frontend.cdx.json"
syft packages "$FRONTEND_IMAGE" -o table="$OUTPUT_DIR/sbom-frontend.txt"

echo "✅ SBOM generation complete!"
echo "Files created in $OUTPUT_DIR:"
ls -la "$OUTPUT_DIR"/sbom-*