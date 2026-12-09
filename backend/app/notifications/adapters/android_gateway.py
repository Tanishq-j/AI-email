"""
Android SMS Gateway Notification Channel Adapter (Spec 02b §6)
==============================================================
"""

import os
import logging
import httpx
from typing import Dict, Any, Optional

from app.notifications.adapters.base import NotificationChannel
from app.notifications.models import (
    DeliveryResult,
    ERROR_INVALID_RECIPIENT,
    ERROR_PROVIDER_UNAVAILABLE,
    ERROR_UNKNOWN,
)

logger = logging.getLogger("maileo.notifications.android_gateway")

ANDROID_GATEWAY_URL = os.getenv("ANDROID_GATEWAY_URL", "").rstrip("/")
ANDROID_GATEWAY_API_KEY = os.getenv("ANDROID_GATEWAY_API_KEY", "")


class AndroidGatewaySmsChannel(NotificationChannel):
    channel_name: str = "android_gateway"

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        self._custom_client = http_client

    async def send(
        self,
        contact: Dict[str, Any],
        template: Dict[str, Any],
        ctx: Dict[str, Any]
    ) -> DeliveryResult:
        to_number = contact.get("value")
        if not to_number:
            return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Missing phone number")

        if not ANDROID_GATEWAY_URL:
            return DeliveryResult(status="blocked", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail="Android SMS gateway not configured")

        text = template.get("minimal_text") or "Critical alert. Open Maileo."
        headers = {
            "Authorization": f"Bearer {ANDROID_GATEWAY_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "to": to_number,
            "message": text
        }

        timeout = httpx.Timeout(connect=3.0, read=15.0, write=5.0, pool=5.0)
        client_ctx = self._custom_client or httpx.AsyncClient(timeout=timeout)

        try:
            async with client_ctx as client:
                res = await client.post(f"{ANDROID_GATEWAY_URL}/send", json=payload, headers=headers)
                if res.status_code in (200, 201, 202):
                    return DeliveryResult(status="delivered", provider_ref=str(res.json().get("id", "")))
                return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=f"Gateway HTTP {res.status_code}")
        except Exception as e:
            return DeliveryResult(status="failed", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
