"""
Slack Platform Connector (Phase 3 Part 2.2)
===========================================

Owns Slack signature verification (preserving ISS-011 fail-closed in prod),
inbound event normalization, outbound post_message preparation, and Slack error
classification.
"""

import hashlib
import hmac
import os
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.agents.platform_agent.base import (
    PlatformConnector,
    PlatformInboundEvent,
    PreparedPlatformAction,
)
from app.dispatch.classifiers import ClassifiedError, parse_retry_after
from app.dispatch.models import HttpInstruction


class SlackConnector(PlatformConnector):
    platform_name = "slack"
    allowed_scopes = (
        "chat:write",
        "channels:read",
        "channels:join",
        "channels:history",
        "groups:read",
        "groups:history",
        "users:read",
        "team:read",
    )

    def resolve_base_url(self, connection_id: Optional[str] = None) -> str:
        return "https://slack.com/api"

    @staticmethod
    def verify_signature(raw_body: bytes, slack_sig: str, slack_ts: str) -> None:
        """
        Verify X-Slack-Signature with 5-minute replay protection.
        Preserves ISS-011: fails closed (HTTP 503) in production if
        SLACK_SIGNING_SECRET is unset.
        """
        if len(raw_body) > 1024 * 1024:
            raise HTTPException(status_code=413, detail="Payload too large")

        try:
            ts_val = int(slack_ts)
            if abs(time.time() - ts_val) > 300:
                raise HTTPException(status_code=400, detail="Expired timestamp")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timestamp")

        signing_secret = os.getenv("SLACK_SIGNING_SECRET", "")
        app_env = (os.getenv("APP_ENV") or "development").strip().lower()
        if not signing_secret:
            if app_env == "production":
                raise HTTPException(status_code=503, detail="Slack webhook signing secret not configured")
            return

        sig_base = f"v0:{slack_ts}:{raw_body.decode('utf-8', errors='replace')}"
        expected_sig = "v0=" + hmac.new(
            signing_secret.encode("utf-8"),
            sig_base.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(slack_sig, expected_sig):
            raise HTTPException(status_code=401, detail="Invalid signature")

    def ingest_event(
        self,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> PlatformInboundEvent:
        event = payload.get("event") or payload
        channel = str(event.get("channel") or payload.get("channel_id") or "")
        user = str(event.get("user") or payload.get("user_id") or "slack-user")
        ts = str(event.get("ts") or payload.get("event_id") or "")
        thread_ts = str(event.get("thread_ts") or ts or "")
        text = str(event.get("text") or "")
        ev_type = str(event.get("type") or payload.get("type") or "message")
        team_id = str(payload.get("team_id") or "")

        return PlatformInboundEvent(
            platform="slack",
            event_type=ev_type,
            external_id=ts or str(payload.get("event_id") or ""),
            thread_id=thread_ts or None,
            channel_or_project=channel,
            sender=user,
            participants=[user] if user else [],
            subject=f"Slack #{channel}" if channel else "Slack message",
            body_untrusted=text,
            raw_metadata={
                "team_id": team_id,
                "channel_id": channel,
                "event_type": ev_type,
            },
        )

    def prepare_outbound_action(
        self,
        action: str,
        params: Dict[str, Any],
    ) -> PreparedPlatformAction:
        if action != "post_message":
            raise ValueError(f"Unsupported Slack action: {action}")
        channel = str(params["channel"])
        text = str(params["text"])
        blocks: Optional[List[Dict[str, Any]]] = params.get("blocks")
        thread_ts: Optional[str] = params.get("thread_ts")

        payload: Dict[str, Any] = {
            "channel": channel,
            "text": text,
            "unfurl_links": False,
        }
        if blocks:
            payload["blocks"] = blocks
        if thread_ts:
            payload["thread_ts"] = thread_ts

        return PreparedPlatformAction(
            platform="slack",
            capability="slack",
            action="post_message",
            target=channel,
            http=HttpInstruction(method="POST", path="/api/chat.postMessage", json=payload),
            requires_approval=True,
        )

    def classify_error(
        self,
        status_code: int,
        body: Any,
        headers: Optional[Dict[str, str]] = None,
    ) -> ClassifiedError:
        hdrs = headers or {}
        if status_code == 429:
            return ClassifiedError(
                code="RATE_LIMITED",
                detail="Slack rate limit exceeded (429)",
                is_retryable=True,
                retry_after_seconds=parse_retry_after(hdrs),
            )
        if isinstance(body, dict) and not body.get("ok", True):
            slack_err = body.get("error", "unknown_error")
            if slack_err in ("invalid_auth", "token_revoked", "account_inactive", "token_expired", "not_authed"):
                return ClassifiedError(
                    code="AUTH_EXPIRED",
                    detail=f"Slack authentication failed: {slack_err}",
                    is_retryable=False,
                    needs_reconnect=True,
                )
            if slack_err == "missing_scope":
                return ClassifiedError(
                    code="SCOPE_MISSING",
                    detail="Slack bot missing required scope",
                    is_retryable=False,
                    needs_reconnect=True,
                )
            if slack_err == "ratelimited":
                return ClassifiedError(
                    code="RATE_LIMITED",
                    detail="Slack ratelimited",
                    is_retryable=True,
                    retry_after_seconds=parse_retry_after(hdrs),
                )
            if slack_err in ("fatal_error", "internal_error", "service_unavailable"):
                return ClassifiedError(
                    code="PLATFORM_UNAVAILABLE",
                    detail=f"Slack server unavailable: {slack_err}",
                    is_retryable=True,
                )
            return ClassifiedError(
                code="INVALID_PAYLOAD",
                detail=f"Slack API error: {slack_err}",
                is_retryable=False,
            )
        if status_code >= 500:
            return ClassifiedError(
                code="PLATFORM_UNAVAILABLE",
                detail=f"Slack 5xx service unavailable ({status_code})",
                is_retryable=True,
            )
        return ClassifiedError(
            code="UNKNOWN",
            detail=f"Unclassified Slack response ({status_code})",
            is_retryable=False,
        )
