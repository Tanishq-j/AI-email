"""
Platform Error Classifiers (Spec 02 §11.5)
===========================================

Standardized error codes:
- RATE_LIMITED
- AUTH_EXPIRED
- CREDENTIAL_REFRESH_FAILED
- CREDENTIAL_NOT_CONNECTED
- SCOPE_MISSING
- FORBIDDEN
- INVALID_PAYLOAD
- PLATFORM_UNAVAILABLE
- N8N_UNAVAILABLE
- EXECUTOR_MISCONFIGURED
- OUTCOME_UNKNOWN
- UNKNOWN
"""

from typing import Dict, Any, Optional, Tuple


class ClassifiedError:
    def __init__(
        self,
        code: str,
        detail: str,
        is_retryable: bool = False,
        retry_after_seconds: Optional[int] = None,
        needs_force_refresh: bool = False,
        needs_reconnect: bool = False
    ):
        self.code = code
        self.detail = detail
        self.is_retryable = is_retryable
        self.retry_after_seconds = retry_after_seconds
        self.needs_force_refresh = needs_force_refresh
        self.needs_reconnect = needs_reconnect


def parse_retry_after(headers: Dict[str, Any]) -> Optional[int]:
    """Extract retry-after header value in seconds if present."""
    if not headers:
        return None
    val = headers.get("retry-after") or headers.get("Retry-After")
    if val:
        try:
            return int(val)
        except (ValueError, TypeError):
            return 30
    return None


def classify_google_error(
    status_code: int,
    body: Any,
    headers: Dict[str, Any],
    action: str = ""
) -> ClassifiedError:
    """Classify Google API response status and body."""
    # Special calendar idempotency case: 409 means already inserted!
    if status_code == 409 and action == "create_event":
        return ClassifiedError(code="ALREADY_EXISTS_SUCCESS", detail="Event already created", is_retryable=False)

    if status_code == 401:
        return ClassifiedError(
            code="AUTH_EXPIRED",
            detail="Google access token expired",
            is_retryable=True,
            needs_force_refresh=True
        )

    if status_code == 429:
        retry_after = parse_retry_after(headers)
        return ClassifiedError(
            code="RATE_LIMITED",
            detail="Google rate limit exceeded (429)",
            is_retryable=True,
            retry_after_seconds=retry_after
        )

    if status_code == 403:
        # Check reasons in body
        body_str = str(body) if body else ""
        if any(r in body_str for r in ("rateLimit", "userRateLimit", "rateLimitExceeded")):
            return ClassifiedError(
                code="RATE_LIMITED",
                detail="Google user rate limit exceeded (403)",
                is_retryable=True
            )
        if any(r in body_str for r in ("insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT")):
            return ClassifiedError(
                code="SCOPE_MISSING",
                detail="Google OAuth missing required capability scope",
                is_retryable=False,
                needs_reconnect=True
            )
        return ClassifiedError(
            code="FORBIDDEN",
            detail="Google access forbidden (403)",
            is_retryable=False
        )

    if status_code in (400, 404, 409, 422):
        return ClassifiedError(
            code="INVALID_PAYLOAD",
            detail=f"Google rejected invalid request ({status_code})",
            is_retryable=False
        )

    if status_code >= 500:
        return ClassifiedError(
            code="PLATFORM_UNAVAILABLE",
            detail=f"Google 5xx service unavailable ({status_code})",
            is_retryable=True
        )

    return ClassifiedError(
        code="UNKNOWN",
        detail=f"Unclassified Google status ({status_code})",
        is_retryable=False
    )


def classify_slack_error(
    status_code: int,
    body: Any,
    headers: Dict[str, Any]
) -> ClassifiedError:
    """Classify Slack API response (HTTP status and ok:false error field)."""
    if status_code == 429:
        retry_after = parse_retry_after(headers)
        return ClassifiedError(
            code="RATE_LIMITED",
            detail="Slack rate limit exceeded (429)",
            is_retryable=True,
            retry_after_seconds=retry_after
        )

    if isinstance(body, dict) and not body.get("ok", True):
        slack_err = body.get("error", "unknown_error")

        if slack_err in ("invalid_auth", "token_revoked", "account_inactive", "token_expired", "not_authed"):
            return ClassifiedError(
                code="AUTH_EXPIRED",
                detail=f"Slack authentication failed: {slack_err}",
                is_retryable=False,
                needs_reconnect=True
            )
        if slack_err == "missing_scope":
            return ClassifiedError(
                code="SCOPE_MISSING",
                detail="Slack bot missing required scope",
                is_retryable=False,
                needs_reconnect=True
            )
        if slack_err == "ratelimited":
            retry_after = parse_retry_after(headers)
            return ClassifiedError(
                code="RATE_LIMITED",
                detail="Slack ratelimited",
                is_retryable=True,
                retry_after_seconds=retry_after
            )
        if slack_err in ("fatal_error", "internal_error", "service_unavailable"):
            return ClassifiedError(
                code="PLATFORM_UNAVAILABLE",
                detail=f"Slack server unavailable: {slack_err}",
                is_retryable=True
            )
        if slack_err in ("channel_not_found", "not_in_channel", "is_archived", "msg_too_long"):
            return ClassifiedError(
                code="INVALID_PAYLOAD",
                detail=f"Slack payload error: {slack_err}",
                is_retryable=False
            )
        return ClassifiedError(
            code="INVALID_PAYLOAD",
            detail=f"Slack API error: {slack_err}",
            is_retryable=False
        )

    if status_code >= 500:
        return ClassifiedError(
            code="PLATFORM_UNAVAILABLE",
            detail=f"Slack 5xx service unavailable ({status_code})",
            is_retryable=True
        )

    return ClassifiedError(
        code="UNKNOWN",
        detail=f"Unclassified Slack response ({status_code})",
        is_retryable=False
    )


def classify_jira_error(
    status_code: int,
    body: Any,
    headers: Dict[str, Any]
) -> ClassifiedError:
    """Classify Jira (Atlassian) API response status."""
    if status_code == 401:
        return ClassifiedError(
            code="AUTH_EXPIRED",
            detail="Atlassian access token expired",
            is_retryable=True,
            needs_force_refresh=True
        )
    if status_code == 403:
        return ClassifiedError(
            code="FORBIDDEN",
            detail="User lacks permission for this Jira project",
            is_retryable=False
        )
    if status_code == 429:
        retry_after = parse_retry_after(headers)
        return ClassifiedError(
            code="RATE_LIMITED",
            detail="Atlassian rate limit exceeded",
            is_retryable=True,
            retry_after_seconds=retry_after
        )
    if status_code in (400, 404, 422):
        return ClassifiedError(
            code="INVALID_PAYLOAD",
            detail=f"Atlassian rejected invalid payload ({status_code})",
            is_retryable=False
        )
    if status_code >= 500:
        return ClassifiedError(
            code="PLATFORM_UNAVAILABLE",
            detail=f"Atlassian 5xx service unavailable ({status_code})",
            is_retryable=True
        )
    return ClassifiedError(
        code="UNKNOWN",
        detail=f"Unclassified Atlassian status ({status_code})",
        is_retryable=False
    )
