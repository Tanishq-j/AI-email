#!/bin/bash
# Maileo Host Metrics Collector (Spec 06 §11.1)
# Runs via systemd timer every minute; writes /var/lib/maileo/metrics.json

set -euo pipefail

METRICS_DIR="/var/lib/maileo"
METRICS_FILE="${METRICS_DIR}/metrics.json"
TMP_FILE="${METRICS_DIR}/metrics.tmp.$$"

mkdir -p "${METRICS_DIR}"

# 1. Memory and Swap (from /proc/meminfo)
MEM_TOTAL_KB=$(grep MemTotal /proc/meminfo | awk '{print $2}')
MEM_AVAIL_KB=$(grep MemAvailable /proc/meminfo | awk '{print $2}')
MEM_USED_KB=$((MEM_TOTAL_KB - MEM_AVAIL_KB))
MEM_PERCENT=$(awk "BEGIN {printf \"%.1f\", (${MEM_USED_KB}/${MEM_TOTAL_KB})*100}")

SWAP_TOTAL_KB=$(grep SwapTotal /proc/meminfo | awk '{print $2}')
SWAP_FREE_KB=$(grep SwapFree /proc/meminfo | awk '{print $2}')
SWAP_USED_KB=$((SWAP_TOTAL_KB - SWAP_FREE_KB))
if [ "${SWAP_TOTAL_KB}" -gt 0 ]; then
    SWAP_PERCENT=$(awk "BEGIN {printf \"%.1f\", (${SWAP_USED_KB}/${SWAP_TOTAL_KB})*100}")
else
    SWAP_PERCENT="0.0"
fi

# 2. Disk Usage (/opt/maileo or root)
DISK_TOTAL_KB=$(df -k / | awk 'NR==2 {print $2}')
DISK_USED_KB=$(df -k / | awk 'NR==2 {print $3}')
DISK_PERCENT=$(df -h / | awk 'NR==2 {print $5}' | tr -d '%')

# 3. CPU Load Averages
LOAD_1M=$(awk '{print $1}' /proc/loadavg)
LOAD_5M=$(awk '{print $2}' /proc/loadavg)
LOAD_15M=$(awk '{print $3}' /proc/loadavg)

# 4. Docker Container States & Memory
CONTAINERS_JSON="[]"
if command -v docker >/dev/null 2>&1; then
    CONTAINERS_JSON=$(docker ps -a --format '{"name":"{{.Names}}","status":"{{.Status}}","running":"{{.State}}"}' | jq -s '.' 2>/dev/null || echo "[]")
fi

# 5. Backup Status (from last_backup.json)
BACKUP_STATUS="null"
if [ -f "${METRICS_DIR}/last_backup.json" ]; then
    BACKUP_STATUS=$(cat "${METRICS_DIR}/last_backup.json")
fi

# 6. Compose Final JSON Atomically
cat <<EOF > "${TMP_FILE}"
{
  "collected_at": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")",
  "system": {
    "memory": {
      "total_mb": $((MEM_TOTAL_KB / 1024)),
      "used_mb": $((MEM_USED_KB / 1024)),
      "available_mb": $((MEM_AVAIL_KB / 1024)),
      "percent": ${MEM_PERCENT}
    },
    "swap": {
      "total_mb": $((SWAP_TOTAL_KB / 1024)),
      "used_mb": $((SWAP_USED_KB / 1024)),
      "percent": ${SWAP_PERCENT}
    },
    "disk": {
      "total_gb": $(awk "BEGIN {printf \"%.1f\", ${DISK_TOTAL_KB}/1048576}"),
      "used_gb": $(awk "BEGIN {printf \"%.1f\", ${DISK_USED_KB}/1048576}"),
      "percent": ${DISK_PERCENT}
    },
    "load": {
      "1m": ${LOAD_1M},
      "5m": ${LOAD_5M},
      "15m": ${LOAD_15M}
    }
  },
  "containers": ${CONTAINERS_JSON},
  "last_backup": ${BACKUP_STATUS}
}
EOF

mv "${TMP_FILE}" "${METRICS_FILE}"
chmod 644 "${METRICS_FILE}"
