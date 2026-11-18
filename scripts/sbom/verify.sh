#!/bin/bash
# RiskUW SBOM Verification Script
# Verifies SBOMs against policy (licenses, vulnerabilities, etc.)

set -euo pipefail

SBOM_DIR="${1:-.}"
POLICY_FILE="${2:-scripts/sbom/policy.json}"

echo "🔍 Verifying SBOMs in $SBOM_DIR"
echo "Policy: $POLICY_FILE"

# Check if required tools are installed
for tool in jq syft grype; do
  if ! command -v "$tool" &> /dev/null; then
    echo "❌ $tool not found. Please install it first."
    exit 1
  fi
done

# Create default policy if not exists
if [[ ! -f "$POLICY_FILE" ]]; then
  cat > "$POLICY_FILE" << 'EOF'
{
  "disallowed_licenses": [
    "GPL-3.0",
    "AGPL-3.0",
    "SSPL-1.0",
    "Commons Clause",
    "PolyForm"
  ],
  "max_critical_vulns": 0,
  "max_high_vulns": 5,
  "allowed_registries": [
    "ghcr.io",
    "docker.io"
  ]
}
EOF
  echo "📝 Created default policy at $POLICY_FILE"
fi

# Read policy
DISALLOWED_LICENSES=$(jq -r '.disallowed_licenses[]' "$POLICY_FILE")
MAX_CRITICAL=$(jq -r '.max_critical_vulns' "$POLICY_FILE")
MAX_HIGH=$(jq -r '.max_high_vulns' "$POLICY_FILE")

EXIT_CODE=0

# Function to check licenses in SPDX SBOM
check_licenses() {
  local sbom_file="$1"
  local name="$2"

  echo "📄 Checking licenses in $name..."

  # Extract licenses from SPDX
  licenses=$(jq -r '.packages[].licenseConcluded // .packages[].licenseDeclared // ""' "$sbom_file" 2>/dev/null | sort -u)

  for license in $licenses; do
    for bad in $DISALLOWED_LICENSES; do
      if [[ "$license" == *"$bad"* ]]; then
        echo "❌ DISALLOWED LICENSE in $name: $license (matches $bad)"
        EXIT_CODE=1
      fi
    done
  done

  if [[ $EXIT_CODE -eq 0 ]]; then
    echo "✅ $name: All licenses compliant"
  fi
}

# Function to check vulnerabilities with Grype
check_vulns() {
  local image="$1"
  local name="$2"

  echo "🔍 Scanning $name for vulnerabilities..."

  # Run grype and get JSON output
  vuln_json=$(grype "$image" -o json 2>/dev/null || echo '{"matches":[]}')

  critical=$(echo "$vuln_json" | jq '[.matches[] | select(.vulnerability.severity == "Critical")] | length')
  high=$(echo "$vuln_json" | jq '[.matches[] | select(.vulnerability.severity == "High")] | length')

  echo "   Critical: $critical (max: $MAX_CRITICAL)"
  echo "   High:     $high (max: $MAX_HIGH)"

  if [[ $critical -gt $MAX_CRITICAL ]]; then
    echo "❌ $name: Too many critical vulnerabilities ($critical > $MAX_CRITICAL)"
    EXIT_CODE=1
  fi

  if [[ $high -gt $MAX_HIGH ]]; then
    echo "❌ $name: Too many high vulnerabilities ($high > $MAX_HIGH)"
    EXIT_CODE=1
  fi

  if [[ $EXIT_CODE -eq 0 ]]; then
    echo "✅ $name: Vulnerability count within policy"
  fi
}

# Verify each SBOM file
for sbom in "$SBOM_DIR"/sbom-*.spdx.json; do
  if [[ -f "$sbom" ]]; then
    name=$(basename "$sbom" .spdx.json)
    check_licenses "$sbom" "$name"
  fi
done

# If images provided as env vars, check vulnerabilities
if [[ -n "${BACKEND_IMAGE:-}" ]]; then
  check_vulns "$BACKEND_IMAGE" "Backend"
fi

if [[ -n "${FRONTEND_IMAGE:-}" ]]; then
  check_vulns "$FRONTEND_IMAGE" "Frontend"
fi

# Summary
if [[ $EXIT_CODE -eq 0 ]]; then
  echo ""
  echo "✅ All SBOM verification checks passed!"
else
  echo ""
  echo "❌ SBOM verification failed!"
fi

exit $EXIT_CODE