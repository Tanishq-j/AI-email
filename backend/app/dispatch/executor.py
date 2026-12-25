"""
Action Executor: Direct HTTP Executor (Spec 02 §11, Spec 07 §6)
===============================================================

Provides:
- DirectExecutor: Executes HTTP requests directly against provider APIs with broker-issued tokens.
- get_executor(): Factory returning DirectExecutor.
"""

import os
import json
import logging
import httpx
from typing import Dict, Any, Optional

from app.dispatch.models import ExecutorRequest, RawPlatformResponse, ActionExecutor
from app.broker.token_broker import get_valid_access_token, load_connection

logger = logging.getLogger("maileo.dispatch")

EXECUTOR_BACKEND = (os.getenv("EXECUTOR_BACKEND") or "direct").lower()

# Allowlisted response headers forwarded to RawPlatformResponse
ALLOWLISTED_RESPONSE_HEADERS = {"retry-after", "content-type", "x-rate-limit-remaining", "x-rate-limit-reset"}
ALLOWED_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def validate_api_path(path: str) -> None:
    """Strict path validation preventing SSRF, traversal, and protocol injection."""
    if not path or not path.startswith("/"):
        raise ValueError(f"API path must start with '/': {path!r}")
    if ".." in path or "\\" in path or "@" in path or "://" in path or any(ord(c) < 32 for c in path):
        raise ValueError(f"Unsafe characters in API path: {path!r}")


def validate_http_method(method: str) -> None:
    if not method or method.upper() not in ALLOWED_HTTP_METHODS:
        raise ValueError(f"Disallowed HTTP method: {method!r}")


# ── Base Exceptions for Dispatcher Parity ────────────────────────────────────

class ExecutorUnavailableError(Exception):
    """Raised when executor or provider cannot be reached before request is sent (safely retryable)."""
    pass


class ExecutorPostSendError(Exception):
    """Raised when executor or provider times out or fails after sending (outcome unknown for writes)."""
    pass


class DirectUnavailableError(ExecutorUnavailableError):
    pass


class DirectPostSendError(ExecutorPostSendError):
    pass


# ── 2. Direct Executor Implementation (Spec 07 §6) ───────────────────────────

class DirectExecutor(ActionExecutor):
    """
    Direct HTTP Executor (Spec 07 §6.1).
    Executes actions directly against provider APIs with broker-issued tokens.
    """

    PROVIDER_BASE_URLS = {
        "gmail": (os.getenv("GMAIL_API_BASE_URL") or "https://gmail.googleapis.com").rstrip("/"),
        "calendar": "https://www.googleapis.com/calendar/v3",
        "google_calendar": "https://www.googleapis.com/calendar/v3",
    }

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        self._custom_client = http_client

    def _resolve_base_url(self, capability: str, connection_id: str) -> str:
        if capability in ("slack", "jira"):
            from app.agents.platform_agent import get_connector

            try:
                return get_connector(capability).resolve_base_url(connection_id)
            except Exception as e:
                raise DirectUnavailableError(str(e))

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
    """Returns the DirectExecutor implementation."""
    return DirectExecutor()
