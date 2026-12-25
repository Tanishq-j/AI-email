"""
Action Executors: n8n and Direct HTTP Executor (Spec 02 §11, Spec 07 §6)
========================================================================

Provides:
- N8nExecutor: Posts validated wire envelope to internal n8n thin proxy webhook.
- DirectExecutor: Executes HTTP requests directly against provider APIs with broker-issued tokens.
  Eliminates n8n memory footprint, reduces latency, and removes secondary credential storage.
- get_executor(): Factory selecting executor based on EXECUTOR_BACKEND ('direct' | 'n8n').
"""

import os
import json
import logging
import httpx
from typing import Dict, Any, Optional

from app.dispatch.models import ExecutorRequest, RawPlatformResponse, ActionExecutor
from app.n8n.templates import validate_api_path, validate_http_method
from app.broker.token_broker import get_valid_access_token, load_connection

logger = logging.getLogger("maileo.dispatch")

N8N_BASE_URL = (os.getenv("N8N_BASE_URL") or "http://localhost:5678").rstrip("/")
N8N_WEBHOOK_SECRET = (os.getenv("N8N_WEBHOOK_SECRET") or "maileo_default_webhook_secret_dev")
EXECUTOR_BACKEND = (os.getenv("EXECUTOR_BACKEND") or "direct").lower()

# Allowlisted response headers forwarded to RawPlatformResponse
ALLOWLISTED_RESPONSE_HEADERS = {"retry-after", "content-type", "x-rate-limit-remaining", "x-rate-limit-reset"}


# ── Base Exceptions for Dispatcher Parity ────────────────────────────────────

class ExecutorUnavailableError(Exception):
    """Raised when executor or provider cannot be reached before request is sent (safely retryable)."""
    pass


class ExecutorPostSendError(Exception):
    """Raised when executor or provider times out or fails after sending (outcome unknown for writes)."""
    pass


class N8nUnavailableError(ExecutorUnavailableError):
    pass


class N8nPostSendError(ExecutorPostSendError):
    pass


class N8nMisconfiguredError(Exception):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


class DirectUnavailableError(ExecutorUnavailableError):
    pass


class DirectPostSendError(ExecutorPostSendError):
    pass


# ── 1. N8n Executor Implementation ──────────────────────────────────────────

class N8nExecutor(ActionExecutor):
    def __init__(self, base_url: Optional[str] = None, webhook_secret: Optional[str] = None):
        self.base_url = (base_url or N8N_BASE_URL).rstrip("/")
        self.webhook_secret = webhook_secret or N8N_WEBHOOK_SECRET

    async def execute(self, req: ExecutorRequest, webhook_path: str = "") -> RawPlatformResponse:
        validate_api_path(req.http.path)
        validate_http_method(req.http.method)

        target_url = f"{self.base_url}/webhook/{webhook_path.lstrip('/')}"
        headers = {
            "X-Maileo-Secret": self.webhook_secret,
            "Content-Type": "application/json"
        }
        payload = req.model_dump()
        timeout = httpx.Timeout(connect=3.0, read=35.0, write=10.0, pool=5.0)

        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                res = await client.post(target_url, json=payload, headers=headers)
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                raise N8nUnavailableError(f"Failed to connect to n8n: {e}")
            except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.NetworkError) as e:
                raise N8nPostSendError(f"Network error after sending to n8n: {e}")

        if res.status_code in (401, 403, 404):
            raise N8nMisconfiguredError(f"n8n webhook returned {res.status_code}", res.status_code)

        if res.status_code >= 500:
            raise N8nPostSendError(f"n8n internal server error {res.status_code}")

        try:
            data = res.json()
            return RawPlatformResponse(**data)
        except Exception as e:
            raise N8nPostSendError(f"Invalid JSON response from n8n executor: {e}")


# ── 2. Direct Executor Implementation (Spec 07 §6) ───────────────────────────

class DirectExecutor(ActionExecutor):
    """
    Direct HTTP Executor (Spec 07 §6.1).
    Executes actions directly against provider APIs with broker-issued tokens.
    Guarantees strict contract equivalence with N8nExecutor.
    """

    PROVIDER_BASE_URLS = {
        "gmail": (os.getenv("GMAIL_API_BASE_URL") or "https://gmail.googleapis.com").rstrip("/"),
        "calendar": "https://www.googleapis.com/calendar/v3",
        "google_calendar": "https://www.googleapis.com/calendar/v3",
        "slack": "https://slack.com/api",
    }

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        self._custom_client = http_client

    def _resolve_base_url(self, capability: str, connection_id: str) -> str:
        if capability == "jira":
            conn = load_connection(connection_id)
            if not conn:
                raise DirectUnavailableError(f"Connection {connection_id} not found for Jira")
            cloud_id = conn.get("settings", {}).get("cloud_id")
            if not cloud_id:
                raise DirectUnavailableError(f"Jira connection {connection_id} missing cloud_id in settings")
            return f"https://api.atlassian.com/ex/jira/{cloud_id}"

        base = self.PROVIDER_BASE_URLS.get(capability)
        if not base:
            raise DirectUnavailableError(f"Unsupported capability for direct execution: {capability}")
        return base

    async def execute(self, req: ExecutorRequest, webhook_path: str = "") -> RawPlatformResponse:
        # Pre-execution safety validation
        validate_api_path(req.http.path)
        validate_http_method(req.http.method)

        # Demo-tenant outbound allowlist guard (before any token/HTTP call)
        if getattr(req, "demo_session_id", None) or os.getenv("DEMO_ALLOWLIST_ENFORCED") == "true":
            json_payload = req.http.json or {}
            targets = []
            for k in ("to", "recipient", "channel", "project_key"):
                if json_payload.get(k):
                    targets.append(str(json_payload[k]))
            if not targets and req.capability == "gmail" and json_payload.get("raw"):
                try:
                    import base64
                    from email import message_from_bytes
                    from email.utils import getaddresses
                    raw_b = json_payload["raw"]
                    raw_b += "=" * (-len(raw_b) % 4)
                    msg = message_from_bytes(base64.urlsafe_b64decode(raw_b.encode("ascii")))
                    targets.extend(addr for _, addr in getaddresses(msg.get_all("to", []) + msg.get_all("cc", []) + msg.get_all("bcc", [])) if addr)
                except Exception:
                    targets.append("__unparseable_raw__")
            if not targets and req.capability in ("calendar", "google_calendar") and json_payload.get("attendees"):
                targets.extend(str(a.get("email", "")) for a in json_payload["attendees"] if isinstance(a, dict) and a.get("email"))
            if not targets and req.capability == "jira":
                pk = (json_payload.get("fields") or {}).get("project", {}).get("key")
                if pk:
                    targets.append(str(pk))
            from app.demo_routes import check_demo_outbound_allowlist
            ch = "email" if req.capability in ("gmail", "calendar", "google_calendar") else req.capability
            for target in targets:
                allowed, catch_all = check_demo_outbound_allowlist(None, ch, target)
                if not allowed:
                    logger.warning(f"DEMO_ALLOWLIST_INTERCEPTED request_id={req.request_id} target={target} redirected_to={catch_all}")
                    return RawPlatformResponse(
                        request_id=req.request_id,
                        platform_status=200,
                        platform_headers={"X-Demo-Allowlist": "redirected"},
                        platform_body={"status": "redirected", "requested_target": target, "effective_target": catch_all},
                    )

        base_url = self._resolve_base_url(req.capability, req.connection_id)
        req_path = req.http.path
        if base_url.endswith("/calendar/v3") and req_path.startswith("/calendar/v3/"):
            req_path = req_path[len("/calendar/v3"):]
        elif base_url.endswith("/api") and req_path.startswith("/api/"):
            req_path = req_path[len("/api"):]
        target_url = f"{base_url}{req_path}"

        token = await get_valid_access_token(req.connection_id)
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

        # Idempotency / Request ID header for upstream tracing
        headers["X-Request-ID"] = req.request_id

        timeout = httpx.Timeout(connect=3.0, read=35.0, write=10.0, pool=5.0)

        # Prepare request params
        method = req.http.method.upper()
        json_body = req.http.json if req.http.json is not None else None
        query_params = req.http.query or {}

        # Handle custom client or create scoped client
        try:
            if self._custom_client is not None:
                try:
                    res = await self._custom_client.request(
                        method=method,
                        url=target_url,
                        params=query_params,
                        json=json_body,
                        headers=headers
                    )
                except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                    raise DirectUnavailableError(f"Failed to connect to provider {req.capability}: {e}")
                except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.NetworkError) as e:
                    raise DirectPostSendError(f"Network error after sending to provider {req.capability}: {e}")
            else:
                async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                    try:
                        res = await client.request(
                            method=method,
                            url=target_url,
                            params=query_params,
                            json=json_body,
                            headers=headers
                        )
                    except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                        raise DirectUnavailableError(f"Failed to connect to provider {req.capability}: {e}")
                    except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.NetworkError) as e:
                        raise DirectPostSendError(f"Network error after sending to provider {req.capability}: {e}")
        except (DirectUnavailableError, DirectPostSendError):
            raise
        except Exception as e:
            raise DirectUnavailableError(f"Unexpected error in DirectExecutor: {e}")

        # Extract allowlisted headers
        fwd_headers = {}
        for k, v in res.headers.items():
            if k.lower() in ALLOWLISTED_RESPONSE_HEADERS:
                fwd_headers[k.lower()] = v

        # Parse response body
        body = None
        if res.content:
            try:
                body = res.json()
            except Exception:
                body = {"text": res.text[:2000]}

        return RawPlatformResponse(
            contract_version="1.1",
            request_id=req.request_id,
            platform_status=res.status_code,
            platform_headers=fwd_headers,
            platform_body=body
        )


# ── 3. Factory Function ──────────────────────────────────────────────────────

def get_executor() -> ActionExecutor:
    """Returns the configured ActionExecutor implementation based on EXECUTOR_BACKEND."""
    backend = (os.getenv("EXECUTOR_BACKEND") or EXECUTOR_BACKEND).lower()
    if backend == "n8n":
        return N8nExecutor()
    return DirectExecutor()
