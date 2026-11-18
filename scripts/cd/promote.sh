#!/bin/bash
# RiskUW Production Promotion Script
# Usage: ./promote.sh [environment] [version]
# Example: ./promote.sh prod v1.2.3

set -euo pipefail

ENVIRONMENT="${1:-}"
VERSION="${2:-}"

if [[ -z "$ENVIRONMENT" || -z "$VERSION" ]]; then
  echo "Usage: $0 <environment> <version>"
  echo "Environments: staging, prod"
  exit 1
fi

if [[ "$ENVIRONMENT" != "staging" && "$ENVIRONMENT" != "prod" ]]; then
  echo "Invalid environment: $ENVIRONMENT. Must be 'staging' or 'prod'"
  exit 1
fi

echo "🚀 Promoting RiskUW to $ENVIRONMENT with version $VERSION"

# Verify ArgoCD CLI is installed
if ! command -v argocd &> /dev/null; then
  echo "❌ ArgoCD CLI not found. Installing..."
  curl -sSL -o /usr/local/bin/argocd https://github.com/argoproj/argo-cd/releases/latest/download/argocd-linux-amd64
  chmod +x /usr/local/bin/argocd
fi

# Verify kubectl is installed
if ! command -v kubectl &> /dev/null; then
  echo "❌ kubectl not found. Please install kubectl first."
  exit 1
fi

# Login to ArgoCD
echo "🔐 Logging into ArgoCD..."
argocd login "${ARGOCD_SERVER:-argocd.example.com}" --auth-token "${ARGOCD_TOKEN}" --grpc-web

# Update Helm values with new version
echo "📝 Updating Helm values for $ENVIRONMENT..."
cd "$(dirname "$0")/../../helm/riskuw"
sed -i "s/tag: .*/tag: $VERSION/" "values-${ENVIRONMENT}.yaml"

# Commit and push the version bump (optional - for GitOps)
if [[ -n "${GITHUB_TOKEN:-}" ]]; then
  git config user.name "github-actions[bot]"
  git config user.email "github-actions[bot]@users.noreply.github.com"
  git add "values-${ENVIRONMENT}.yaml"
  git commit -m "chore: bump ${ENVIRONMENT} version to ${VERSION}" || echo "No changes to commit"
  git push origin main
fi

# Sync ArgoCD application
APP_NAME="riskuw-${ENVIRONMENT}"
echo "🔄 Syncing ArgoCD application: $APP_NAME"
argocd app sync "$APP_NAME" --namespace argocd --grpc-web

# Wait for sync to complete
echo "⏳ Waiting for sync to complete..."
argocd app wait "$APP_NAME" --namespace argocd --grpc-web --timeout 600

# Check if Argo Rollouts is available for canary promotion
if command -v kubectl-argo-rollouts &> /dev/null || kubectl plugin list | grep -q rollouts; then
  echo "🎯 Promoting canary to 100%..."
  kubectl argo rollouts promote "riskuw-backend" -n "riskuw-${ENVIRONMENT}" --full || echo "⚠️ Rollout promotion skipped (not using Argo Rollouts or already at 100%)"
else
  echo "ℹ️ Argo Rollouts not installed, skipping canary promotion"
fi

# Verify deployment health
echo "🏥 Verifying deployment health..."
kubectl get pods -n "riskuw-${ENVIRONMENT}" -l app.kubernetes.io/instance=riskuw

echo "✅ Promotion to $ENVIRONMENT completed successfully!"
echo "🌐 Application should be available at: https://${ENVIRONMENT}.riskuw.example.com"