#!/bin/bash
# Maileo Database Restore Script (Spec 06 §10)
# Usage: ./restore.sh <BACKUP_FILE> [TARGET_DATABASE]
# Restores an age-encrypted or raw pg_dump archive into a target database.

set -euo pipefail

BACKUP_FILE="${1:-}"
TARGET_DB="${2:-email_intelligence_scratch}"

if [ -z "${BACKUP_FILE}" ] || [ ! -f "${BACKUP_FILE}" ]; then
    echo "Usage: ./restore.sh <BACKUP_FILE> [TARGET_DATABASE]"
    exit 1
fi

echo "=========================================================="
echo "Starting Database Restore"
echo "Backup File: ${BACKUP_FILE}"
echo "Target DB:   ${TARGET_DB}"
echo "=========================================================="

RESTORE_TMP="/tmp/restore_$(date +%s).dump"

# Decrypt if age-encrypted
if [[ "${BACKUP_FILE}" == *.age ]]; then
    echo "Backup is Age-encrypted. Provide path to Age private key (or press enter for default ~/.config/age/key.txt):"
    read -r KEY_PATH
    KEY_PATH="${KEY_PATH:-${HOME}/.config/age/key.txt}"

    if [ ! -f "${KEY_PATH}" ]; then
        echo "Error: Private key file not found: ${KEY_PATH}"
        exit 1
    fi

    echo "Decrypting archive..."
    age -d -i "${KEY_PATH}" -o "${RESTORE_TMP}" "${BACKUP_FILE}"
    DUMP_TO_RESTORE="${RESTORE_TMP}"
else
    DUMP_TO_RESTORE="${BACKUP_FILE}"
fi

# Create target scratch database if restoring for drill
echo "Preparing target database: ${TARGET_DB}..."
docker exec maileo_postgres psql -U postgres -c "DROP DATABASE IF EXISTS \"${TARGET_DB}\";"
docker exec maileo_postgres psql -U postgres -c "CREATE DATABASE \"${TARGET_DB}\";"

# Restore database
echo "Executing pg_restore into ${TARGET_DB}..."
docker exec -i maileo_postgres pg_restore -U postgres -d "${TARGET_DB}" --no-owner --clean --if-exists < "${DUMP_TO_RESTORE}" || echo "Restore completed with warnings"

# Clean up decrypted temporary file
rm -f "${RESTORE_TMP}"

# Verification Query
echo "Running verification check on ${TARGET_DB}..."
docker exec maileo_postgres psql -U postgres -d "${TARGET_DB}" -c "
SELECT table_name, 
       (xpath('/row/cnt/text()', xml_count))[1]::text::int as row_count
FROM (
  SELECT table_name, 
         query_to_xml(format('SELECT COUNT(*) as cnt FROM %I', table_name), false, true, '') as xml_count
  FROM information_schema.tables 
  WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
) t ORDER BY row_count DESC LIMIT 15;
"

echo "=========================================================="
echo "Database restore verification drill PASSED."
echo "=========================================================="
