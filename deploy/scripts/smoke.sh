#!/bin/bash
# Maileo Post-Deploy Smoke Checks (Spec 06 §13)
# Usage: ./smoke.sh [BASE_URL] (default: http://localhost:8000)

set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"
echo "Running smoke checks against: ${BASE_URL}"

# 1. Health Liveness Probe
echo -n "Checking /health ... "
HEALTH_RESP=$(curl -s -f -m 5 "${BASE_URL}/health" || echo "FAILED")
if [[ "${HEALTH_RESP}" == *"healthy"* || "${HEALTH_RESP}" == *"ok"* ]]; then
    echo "PASS"
else
    echo "FAIL (Response: ${HEALTH_RESP})"
    exit 1
fi

# 2. Health Readiness Probe
echo -n "Checking /health/ready ... "
READY_RESP=$(curl -s -f -m 5 "${BASE_URL}/health/ready" || echo "FAILED")
if [[ "${READY_RESP}" == *"ready"* ]]; then
    echo "PASS"
else
    echo "FAIL (Response: ${READY_RESP})"
    exit 1
fi

# 3. Security Response Headers
echo -n "Checking security headers ... "
HEADERS=$(curl -s -I -m 5 "${BASE_URL}/health")
if echo "${HEADERS}" | grep -qi "X-Content-Type-Options: nosniff" && \
   echo "${HEADERS}" | grep -qi "Referrer-Policy: no-referrer" && \
   echo "${HEADERS}" | grep -qi "frame-ancestors 'none'"; then
    echo "PASS"
else
    echo "FAIL (Missing required security headers)"
    echo "${HEADERS}"
    exit 1
fi

# 4. CORS Header Check
echo -n "Checking CORS protection ... "
CORS_HEADERS=$(curl -s -I -X OPTIONS -H "Origin: https://malicious-site.com" -H "Access-Control-Request-Method: GET" "${BASE_URL}/health")
if echo "${CORS_HEADERS}" | grep -qi "Access-Control-Allow-Origin: https://malicious-site.com"; then
    echo "FAIL (CORS reflects arbitrary origins)"
    exit 1
else
    echo "PASS (Disallowed origin rejected)"
fi

echo "All smoke checks PASSED."
exit 0
