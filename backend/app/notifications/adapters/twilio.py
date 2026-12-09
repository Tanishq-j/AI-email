"""
Twilio SMS and Voice Notification Channel Adapters (Spec 02b §6)
===============================================================
"""

import os
import logging
import httpx
from typing import Dict, Any, Optional

from app.notifications.adapters.base import NotificationChannel
from app.notifications.models import (
    DeliveryResult,
    ERROR_INVALID_RECIPIENT,
    ERROR_TRIAL_RESTRICTED,
    ERROR_INSUFFICIENT_FUNDS,
    ERROR_RATE_LIMITED,
    ERROR_PROVIDER_UNAVAILABLE,
    ERROR_UNKNOWN,
)

logger = logging.getLogger("maileo.notifications.twilio")

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "")
APP_BASE_URL = (os.getenv("APP_BASE_URL") or "http://localhost:8000").rstrip("/")


def _update_provider_state_limited(reason: str):
    from app.notifications.service import update_provider_state_limited
    update_provider_state_limited(reason)


class TwilioSmsChannel(NotificationChannel):
    channel_name: str = "twilio_sms"

    def __init__(
        self,
        account_sid: Optional[str] = None,
        auth_token: Optional[str] = None,
        from_number: Optional[str] = None,
        http_client: Optional[httpx.AsyncClient] = None
    ):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number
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

        sid = self.account_sid or os.getenv("TWILIO_ACCOUNT_SID") or TWILIO_ACCOUNT_SID
        token = self.auth_token or os.getenv("TWILIO_AUTH_TOKEN") or TWILIO_AUTH_TOKEN
        from_num = self.from_number or os.getenv("TWILIO_FROM_NUMBER") or TWILIO_FROM_NUMBER

        if not sid or not token or not from_num:
            return DeliveryResult(status="blocked", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail="Twilio SMS not configured")

        text = template.get("minimal_text") or "Critical alert. Open Maileo."
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        status_callback = f"{APP_BASE_URL}/api/v1/webhooks/twilio/status"

        data = {
            "To": to_number,
            "From": from_num,
            "Body": text,
            "StatusCallback": status_callback
        }

        timeout = httpx.Timeout(connect=3.0, read=15.0, write=5.0, pool=5.0)
        client_ctx = self._custom_client or httpx.AsyncClient(timeout=timeout, auth=(sid, token))

        try:
            async with client_ctx as client:
                res = await client.post(url, data=data)
                body = res.json() if res.content else {}

                if res.status_code in (200, 201):
                    sid = body.get("sid", "")
                    return DeliveryResult(status="sent", provider_ref=sid)

                # Error mapping (Spec 02b §6)
                code = body.get("code")
                msg = body.get("message", res.text[:200])

                if code == 21608:  # Unverified recipient on trial account
                    _update_provider_state_limited("Twilio trial: recipient number unverified")
                    return DeliveryResult(status="failed", error_code=ERROR_TRIAL_RESTRICTED, error_detail=msg)
                elif code == 20003:  # Insufficient funds
                    _update_provider_state_limited("Twilio account has insufficient funds")
                    return DeliveryResult(status="failed", error_code=ERROR_INSUFFICIENT_FUNDS, error_detail=msg)
                elif code == 21211:  # Invalid phone number
                    return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail=msg)
                elif res.status_code == 429:
                    return DeliveryResult(status="failed", error_code=ERROR_RATE_LIMITED, error_detail=msg)
                else:
                    return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=f"Twilio error {code}: {msg}")

        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            return DeliveryResult(status="failed", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.NetworkError) as e:
            return DeliveryResult(status="outcome_unknown", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
        except Exception as e:
            return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=str(e))


class TwilioVoiceChannel(NotificationChannel):
    channel_name: str = "twilio_voice"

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

        if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN or not TWILIO_FROM_NUMBER:
            return DeliveryResult(status="blocked", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail="Twilio Voice not configured")

        text = template.get("minimal_text") or "Critical alert. Please open your Maileo dashboard immediately."
        twiml = f"<Response><Say voice='Polly.Joanna'>{text}</Say></Response>"
        url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Calls.json"
        status_callback = f"{APP_BASE_URL}/api/v1/webhooks/twilio/status"

        data = {
            "To": to_number,
            "From": TWILIO_FROM_NUMBER,
            "Twiml": twiml,
            "StatusCallback": status_callback
        }

        timeout = httpx.Timeout(connect=3.0, read=15.0, write=5.0, pool=5.0)
        client_ctx = self._custom_client or httpx.AsyncClient(timeout=timeout, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN))

        try:
            async with client_ctx as client:
                res = await client.post(url, data=data)
                body = res.json() if res.content else {}

                if res.status_code in (200, 201):
                    sid = body.get("sid", "")
                    return DeliveryResult(status="sent", provider_ref=sid)

                code = body.get("code")
                msg = body.get("message", res.text[:200])

                if code == 21608:
                    _update_provider_state_limited("Twilio trial: recipient number unverified")
                    return DeliveryResult(status="failed", error_code=ERROR_TRIAL_RESTRICTED, error_detail=msg)
                elif code == 20003:
                    _update_provider_state_limited("Twilio account has insufficient funds")
                    return DeliveryResult(status="failed", error_code=ERROR_INSUFFICIENT_FUNDS, error_detail=msg)
                elif code == 21211:
                    return DeliveryResult(status="failed", error_code=ERROR_INVALID_RECIPIENT, error_detail=msg)
                elif res.status_code == 429:
                    return DeliveryResult(status="failed", error_code=ERROR_RATE_LIMITED, error_detail=msg)
                else:
                    return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=f"Twilio voice error {code}: {msg}")

        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            return DeliveryResult(status="failed", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.NetworkError) as e:
            return DeliveryResult(status="outcome_unknown", error_code=ERROR_PROVIDER_UNAVAILABLE, error_detail=str(e))
        except Exception as e:
            return DeliveryResult(status="failed", error_code=ERROR_UNKNOWN, error_detail=str(e))
