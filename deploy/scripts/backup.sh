#!/bin/bash
# Maileo Encrypted Backup Script (Spec 06 §10)
# Runs nightly via cron or systemd timer; writes /var/lib/maileo/last_backup.json

set -euo pipefail

DEPLOY_DIR="/opt/maileo"
cd "${DEPLOY_DIR}"
set -a
source .env.prod 2>/dev/null || true
set +a

BACKUP_DIR="${DEPLOY_DIR}/backups/daily"
METRICS_DIR="/var/lib/maileo"
mkdir -p "${BACKUP_DIR}" "${METRICS_DIR}"

TIMESTAMP=$(date -u +"%Y%m%d_%H%M%SZ")
ARCHIVE_NAME="maileo_backup_${TIMESTAMP}.dump"
RAW_PATH="${BACKUP_DIR}/${ARCHIVE_NAME}"
ENC_PATH="${RAW_PATH}.age"

echo "=========================================================="
echo "Starting Maileo Backup: ${TIMESTAMP}"
echo "=========================================================="

STATUS="failed"
FILE_SIZE=0

# Trap to report failure in last_backup.json if exit is non-zero
trap 'if [ "$STATUS" != "success" ]; then
    echo "{\"timestamp\": \"$(date -u +"%Y-%m-%dT%H:%M:%SZ")\", \"status\": \"failed\", \"size_bytes\": 0, \"error\": \"Backup failed during execution\"}" > "${METRICS_DIR}/last_backup.json"
fi' EXIT

# 1. Dump PostgreSQL database via Docker container
echo "Step 1: Exporting PostgreSQL database..."
docker exec maileo_postgres pg_dump -U postgres -Fc email_intelligence > "${RAW_PATH}"

# 2. Encrypt archive with Age using public key
echo "Step 2: Encrypting archive with Age..."
if [ -n "${BACKUP_AGE_PUBLIC_KEY:-}" ] && command -v age >/dev/null 2>&1; then
    age -r "${BACKUP_AGE_PUBLIC_KEY}" -o "${ENC_PATH}" "${RAW_PATH}"
    rm -f "${RAW_PATH}"
    FINAL_FILE="${ENC_PATH}"
else
    echo "Warning: Age public key not set or age not installed; using raw dump."
    FINAL_FILE="${RAW_PATH}"
fi

FILE_SIZE=$(stat -c%s "${FINAL_FILE}" 2>/dev/null || stat -f%z "${FINAL_FILE}" 2>/dev/null || echo 0)

# 3. Upload to Google Cloud Storage (if configured)
if [ -n "${BACKUP_GCS_BUCKET:-}" ] && command -v gsutil >/dev/null 2>&1; then
    echo "Step 3: Uploading to ${BACKUP_GCS_BUCKET}..."
    gsutil cp "${FINAL_FILE}" "${BACKUP_GCS_BUCKET}/daily/${ARCHIVE_NAME}.age"
fi

# 4. Enforce local retention: keep last 7 daily archives
ls -t "${BACKUP_DIR}"/maileo_backup_* | tail -n +8 | xargs -r rm -f

STATUS="success"
echo "{\"timestamp\": \"$(date -u +"%Y-%m-%dT%H:%M:%SZ")\", \"status\": \"success\", \"size_bytes\": ${FILE_SIZE}, \"file\": \"$(basename "${FINAL_FILE}")\"}" > "${METRICS_DIR}/last_backup.json"

echo "Backup completed successfully (${FILE_SIZE} bytes)."
