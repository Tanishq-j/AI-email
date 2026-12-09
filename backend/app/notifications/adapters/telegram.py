"""
Telegram Notification Channel Adapter (Spec 02b §6)
===================================================
"""

import os
import logging
import httpx
from typing import Dict, Any, Optional

from app.notifications.adapters.base import NotificationChannel
from app.notifications.models import (
    DeliveryResult,
    ERROR_RECIPIENT_BLOCKED,
    ERROR_RATE_LIMITED,
    ERROR_INVALID_RECIPIENT,
    ERROR_PROVIDER_UNAVAILABLE,
    ERROR_UNKNOWN,
)

logger = logging.getLogger("maileo.notifications.telegram")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")


class TelegramChannel(NotificationChannel):
    channel_name: str = "telegram"

    def __init__(self, bot_token: Optional[str] = None, http_client: Optional[httpx.AsyncClient] = None):
        self.bot_token = bot_token or TELEGRAM_BOT_TOKEN
        self._custom_client = http_client

    async def send(
        self,
        contact: Dict[str, Any],
        template: Dict[str, Any],
        ctx: Dict[str, Any]
    ) -> DeliveryResult:
        chat_id = contact.get("value")
        if not chat_id:
            return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail="Missing chat_id")

        token = self.bot_token or os.getenv("TELEGRAM_BOT_TOKEN") or TELEGRAM_BOT_TOKEN
        if not token:
            return DeliveryResult(status="blocked", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail="Telegram bot token not configured")

        alert_id = ctx.get("alert_id", "")
        text = template.get("minimal_text") or template.get("text", "Critical alert. Open Maileo.")
        ack_url = template.get("ack_url")

        # Inline keyboard with Acknowledge and direct link
        buttons = []
        if ack_url:
            buttons.append([{"text": "✅ Acknowledge", "url": ack_url}])
        elif alert_id:
            buttons.append([{"text": "✅ Acknowledge", "callback_data": f"ack:{alert_id}"}])

        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
        }
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}

        url = f"https://api.telegram.org/bot{token}/sendMessage"

        client_ctx = self._custom_client or httpx.AsyncClient(timeout=10.0)
        try:
            async with client_ctx as client:
                res = await client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    msg_id = str(data.get("result", {}).get("message_id", ""))
                    return DeliveryResult(status="delivered", provider_ref=msg_id)

                if res.status_code == 403:
                    return DeliveryResult(
                        status="failed",
                        error_code=ERROR_RECIPIENT_BLOCKED,
                        error_detail="Bot was blocked by user"
                    )
                elif res.status_code == 429:
                    return DeliveryResult(
                        status="failed",
                        error_code=ERROR_RATE_LIMITED,
                        error_detail="Telegram API rate limit"
                    )
                elif res.status_code in (400, 404):
                    return DeliveryResult(
                        status="failed",
                        error_code=ERROR_INVALID_RECIPIENT,
                        error_detail=f"Invalid chat_id: {res.text}"
                    )
                else:
                    return DeliveryResult(
                        status="failed",
                        error_code=ERROR_UNKNOWN,
                        error_detail=f"HTTP {res.status_code}: {res.text[:200]}"
                    )
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            return DeliveryResult(status="failed", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.NetworkError) as e:
            return DeliveryResult(status="outcome_unknown", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
        except Exception as e:
            return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=str(e))
