#!/bin/bash
# Maileo Continuous Deployment Script (Spec 06 §9)
# Usage: ./deploy.sh <IMAGE_TAG>
# Takes a database snapshot, pulls image, runs preflight, migrates, starts containers,
# waits for /health/ready, runs smoke checks, and automatically rolls back on failure.

set -euo pipefail

TARGET_TAG="${1:-latest}"
DEPLOY_DIR="/opt/maileo"
cd "${DEPLOY_DIR}"

LOCK_FILE="/tmp/maileo_deploy.lock"
exec 200>"${LOCK_FILE}"
flock -n 200 || { echo "Another deployment is already in progress. Aborting."; exit 1; }

echo "=========================================================="
echo "Starting deployment for tag: ${TARGET_TAG}"
echo "Time: $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
echo "=========================================================="

# Save currently running image tag for rollback
CURRENT_TAG=$(grep "BACKEND_IMAGE=" .env.prod 2>/dev/null | cut -d':' -f2 || echo "latest")
echo "Active image tag before deploy: ${CURRENT_TAG}"

# 1. Take a quick pg_dump snapshot
echo "Step 1: Snapshotting active database..."
mkdir -p backups/snapshots
SNAPSHOT_FILE="backups/snapshots/pre_deploy_${CURRENT_TAG}_$(date +%s).dump"
if docker ps --format '{{.Names}}' | grep -q 'maileo_postgres'; then
    docker exec maileo_postgres pg_dump -U postgres -Fc email_intelligence > "${SNAPSHOT_FILE}" || echo "Warning: Snapshot failed (db might be down)"
    # Keep last 3 snapshots only
    ls -t backups/snapshots/pre_deploy_*.dump | tail -n +4 | xargs -r rm -f
fi

# 2. Pull target image from GHCR
echo "Step 2: Pulling image: ${TARGET_TAG}..."
sed -i "s|BACKEND_IMAGE=.*|BACKEND_IMAGE=${REGISTRY_IMAGE:-ghcr.io/organization/maileo-backend}:${TARGET_TAG}|" .env.prod
docker compose -f docker-compose.prod.yml pull backend worker beat

# 3. Run Preflight verification
echo "Step 3: Running preflight checks..."
docker run --rm --env-file .env.prod --network maileo_internal \
    "${REGISTRY_IMAGE:-ghcr.io/organization/maileo-backend}:${TARGET_TAG}" \
    python deploy/scripts/preflight.py || {
        echo "Preflight checks FAILED. Aborting deploy."
        ./deploy/scripts/rollback.sh "${CURRENT_TAG}"
        exit 1
    }

# 4. Run database migrations as one-off container using MIGRATION_DATABASE_URL
echo "Step 4: Applying database migrations..."
docker run --rm --env-file .env.prod --network maileo_internal \
    "${REGISTRY_IMAGE:-ghcr.io/organization/maileo-backend}:${TARGET_TAG}" \
    python -c "from app.database import run_migrations; run_migrations()" || {
        echo "Migrations failed! Rolling back..."
        ./deploy/scripts/rollback.sh "${CURRENT_TAG}"
        exit 1
    }

# 5. Bring up updated services
echo "Step 5: Updating containers..."
docker compose -f docker-compose.prod.yml up -d --remove-orphans

# 6. Wait for /health/ready probe
echo "Step 6: Waiting for backend readiness..."
READY=false
for i in {1..20}; do
    if curl -s -f http://localhost:8000/health/ready >/dev/null 2>&1; then
        READY=true
        break
    fi
    sleep 3
done

if [ "$READY" != "true" ]; then
    echo "Health readiness probe FAILED after 60s. Triggering automatic rollback!"
    ./deploy/scripts/rollback.sh "${CURRENT_TAG}"
    exit 1
fi

# 7. Run smoke checks
echo "Step 7: Running smoke tests..."
if ! ./deploy/scripts/smoke.sh "http://localhost:8000"; then
    echo "Smoke tests FAILED. Triggering automatic rollback!"
    ./deploy/scripts/rollback.sh "${CURRENT_TAG}"
    exit 1
fi

# 8. Clean up unused images
docker image prune -f --filter "until=168h"

echo "=========================================================="
echo "Deployment of ${TARGET_TAG} completed successfully!"
echo "=========================================================="
exit 0
