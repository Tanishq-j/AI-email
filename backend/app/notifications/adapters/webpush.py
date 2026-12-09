"""
Web Push Notification Channel Adapter (Spec 02b §6)
===================================================
"""

import os
import json
import logging
import httpx
from typing import Dict, Any, Optional

from app.notifications.adapters.base import NotificationChannel
from app.notifications.models import (
    DeliveryResult,
    ERROR_INVALID_RECIPIENT,
    ERROR_RATE_LIMITED,
    ERROR_PROVIDER_UNAVAILABLE,
    ERROR_UNKNOWN,
)

logger = logging.getLogger("maileo.notifications.webpush")

VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_CLAIM_EMAIL = (os.getenv("VAPID_CLAIM_EMAIL") or "admin@maileo.local")


class WebPushChannel(NotificationChannel):
    channel_name: str = "webpush"

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        self._custom_client = http_client

    async def send(
        self,
        contact: Dict[str, Any],
        template: Dict[str, Any],
        ctx: Dict[str, Any]
    ) -> DeliveryResult:
        sub_raw = contact.get("value")
        if not sub_raw:
            return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Missing subscription")

        try:
            subscription = json.loads(sub_raw) if isinstance(sub_raw, str) else sub_raw
        except Exception:
            return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Malformed subscription JSON")

        endpoint = subscription.get("endpoint")
        if not endpoint:
            return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Missing push endpoint")

        minimal_text = template.get("minimal_text") or template.get("text", "Critical: Open Maileo.")
        payload_data = json.dumps({
            "title": template.get("title", "Maileo Critical Alert"),
            "body": minimal_text,
            "url": template.get("ack_url", "/"),
            "alert_id": ctx.get("alert_id")
        })

        # Try pywebpush if available, otherwise direct HTTP POST with standard headers
        try:
            from pywebpush import webpush, WebPushException
            try:
                webpush(
                    subscription_info=subscription,
                    data=payload_data,
                    vapid_private_key=VAPID_PRIVATE_KEY or "dev_private_key",
                    vapid_claims={"sub": f"mailto:{VAPID_CLAIM_EMAIL}"}
                )
                return DeliveryResult(status="delivered", provider_ref=endpoint[:50])
            except WebPushException as ex:
                res = ex.response
                if res is not None and res.status_code in (404, 410):
                    return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Subscription expired/unregistered (410)")
                if res is not None and res.status_code == 429:
                    return DeliveryResult(status="failed", error_code=ERROR_RATE_LIMITED, error_detail="Push service rate limited")
                return DeliveryResult(status="failed", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(ex))
        except ImportError:
            # Fallback direct HTTP POST for test harnesses and lightweight environments
            client_ctx = self._custom_client or httpx.AsyncClient(timeout=10.0)
            try:
                async with client_ctx as client:
                    headers = {"Content-Type": "application/json", "TTL": "60"}
                    res = await client.post(endpoint, content=payload_data, headers=headers)
                    if res.status_code in (200, 201, 202):
                        return DeliveryResult(status="delivered", provider_ref=endpoint[:50])
                    if res.status_code in (404, 410):
                        return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Subscription expired (410)")
                    return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=f"HTTP {res.status_code}")
            except Exception as e:
                return DeliveryResult(status="failed", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
