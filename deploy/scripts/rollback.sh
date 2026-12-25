#!/bin/bash
# Maileo Deployment Rollback Script (Spec 06 §9)
# Usage: ./rollback.sh <PREVIOUS_TAG>

set -euo pipefail

PREV_TAG="${1:-latest}"
DEPLOY_DIR="/opt/maileo"
cd "${DEPLOY_DIR}"

echo "=========================================================="
echo "ROLLING BACK to previous image tag: ${PREV_TAG}"
echo "Time: $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
echo "=========================================================="

sed -i "s|BACKEND_IMAGE=.*|BACKEND_IMAGE=${REGISTRY_IMAGE:-ghcr.io/organization/maileo-backend}:${PREV_TAG}|" .env.prod
docker compose -f docker-compose.prod.yml up -d backend worker beat

echo "Waiting for rolled-back container readiness..."
for i in {1..15}; do
    if curl -s -f http://localhost:8000/health/ready >/dev/null 2>&1; then
        echo "Rollback to ${PREV_TAG} succeeded and verified healthy."
        exit 0
    fi
    sleep 2
done

echo "CRITICAL: Rolled back container also failed readiness probe!"
exit 1
