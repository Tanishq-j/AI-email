"""
Jira Platform Connector (Phase 3 Part 2.3)
==========================================

Owns Jira (Atlassian 3LO) token refresh, base URL resolution (cloud_id),
inbound webhook event normalization, outbound create_issue/add_comment
preparation (with ADF conversion), and Jira error classification.
"""

import os
from typing import Any, Dict, Optional

import httpx

from app.agents.platform_agent.base import (
    PlatformConnector,
    PlatformInboundEvent,
    PreparedPlatformAction,
)
from app.dispatch.adf import text_to_adf
from app.dispatch.classifiers import ClassifiedError, parse_retry_after
from app.dispatch.models import HttpInstruction


class JiraConnector(PlatformConnector):
    platform_name = "jira"
    allowed_scopes = (
        "read:jira-work",
        "write:jira-work",
        "read:jira-user",
        "read:me",
        "manage:jira-webhook",
        "offline_access",
    )

    def resolve_base_url(self, connection_id: Optional[str] = None) -> str:
        if not connection_id:
            raise ValueError("connection_id is required to resolve Jira cloud_id")
        from app.broker.token_broker import load_connection

        conn = load_connection(connection_id)
        if not conn:
            raise RuntimeError(f"Connection {connection_id} not found for Jira")
        cloud_id = (conn.get("settings") or {}).get("cloud_id")
        if not cloud_id:
            raise RuntimeError(f"Jira connection {connection_id} missing cloud_id in settings")
        return f"https://api.atlassian.com/ex/jira/{cloud_id}"

    @staticmethod
    async def refresh_tokens(refresh_token: str) -> Dict[str, Any]:
        """Exchange Atlassian (Jira) refresh token for new access and rotating refresh token."""
        from app.broker.token_broker import CredentialRefreshFailed, TransientProviderError

        url = "https://auth.atlassian.com/oauth/token"
        payload = {
            "grant_type": "refresh_token",
            "client_id": os.getenv("ATLASSIAN_CLIENT_ID", ""),
            "client_secret": os.getenv("ATLASSIAN_CLIENT_SECRET", ""),
            "refresh_token": refresh_token,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                res = await client.post(url, json=payload)
            except httpx.RequestError as e:
                raise TransientProviderError(f"Network error refreshing Atlassian token: {e}")

        if res.status_code in (400, 401):
            raise CredentialRefreshFailed(f"Atlassian refresh rejected: {res.status_code} {res.text}")
        if res.status_code >= 500:
            raise TransientProviderError(f"Atlassian 5xx during refresh: {res.status_code}")
        if res.status_code != 200:
            raise CredentialRefreshFailed(f"Unexpected Atlassian token response: {res.status_code}")

        data = res.json()
        return {
            "access_token": data["access_token"],
            "expires_in": data.get("expires_in", 3600),
            "refresh_token": data.get("refresh_token"),
        }

    def ingest_event(
        self,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> PlatformInboundEvent:
        issue = payload.get("issue") or {}
        fields = issue.get("fields") or {}
        comment = payload.get("comment") or {}
        issue_key = str(issue.get("key") or payload.get("issue_key") or "")
        project_key = str((fields.get("project") or {}).get("key") or (issue_key.split("-")[0] if "-" in issue_key else ""))
        author = str((comment.get("author") or fields.get("reporter") or payload.get("user") or {}).get("displayName") or "jira-user")
        summary = str(fields.get("summary") or f"Jira {issue_key}".strip())
        body_text = str(comment.get("body") or fields.get("description") or summary)
        ev_type = str(payload.get("webhookEvent") or "jira:issue_updated")

        return PlatformInboundEvent(
            platform="jira",
            event_type=ev_type,
            external_id=str(comment.get("id") or issue.get("id") or issue_key),
            thread_id=issue_key or None,
            channel_or_project=project_key,
            sender=author,
            participants=[author] if author else [],
            subject=f"[{issue_key}] {summary}".strip() if issue_key else summary,
            body_untrusted=body_text,
            raw_metadata={
                "project_key": project_key,
                "issue_key": issue_key,
                "event_type": ev_type,
            },
        )

    def prepare_outbound_action(
        self,
        action: str,
        params: Dict[str, Any],
    ) -> PreparedPlatformAction:
        if action == "create_issue":
            project_key = str(params["project_key"])
            summary = str(params["summary"])
            description = str(params.get("description") or "")
            issue_type = str(params.get("issue_type") or "Task")
            instr = HttpInstruction(
                method="POST",
                path="/rest/api/3/issue",
                json={
                    "fields": {
                        "project": {"key": project_key},
                        "summary": summary,
                        "description": text_to_adf(description),
                        "issuetype": {"name": issue_type},
                    }
                },
            )
            target = project_key
        elif action == "add_comment":
            issue_key = str(params["issue_key"])
            body = str(params["body"])
            instr = HttpInstruction(
                method="POST",
                path=f"/rest/api/3/issue/{issue_key}/comment",
                json={"body": text_to_adf(body)},
            )
            target = issue_key
        else:
            raise ValueError(f"Unsupported Jira action: {action}")

        return PreparedPlatformAction(
            platform="jira",
            capability="jira",
            action=action,
            target=target,
            http=instr,
            requires_approval=True,
        )

    def classify_error(
        self,
        status_code: int,
        body: Any,
        headers: Optional[Dict[str, str]] = None,
    ) -> ClassifiedError:
        hdrs = headers or {}
        if status_code == 401:
            return ClassifiedError(
                code="AUTH_EXPIRED",
                detail="Atlassian access token expired",
                is_retryable=True,
                needs_force_refresh=True,
            )
        if status_code == 403:
            return ClassifiedError(
                code="FORBIDDEN",
                detail="User lacks permission for this Jira project",
                is_retryable=False,
            )
        if status_code == 429:
            return ClassifiedError(
                code="RATE_LIMITED",
                detail="Atlassian rate limit exceeded",
                is_retryable=True,
                retry_after_seconds=parse_retry_after(hdrs),
            )
        if status_code in (400, 404, 422):
            return ClassifiedError(
                code="INVALID_PAYLOAD",
                detail=f"Atlassian rejected invalid payload ({status_code})",
                is_retryable=False,
            )
        if status_code >= 500:
            return ClassifiedError(
                code="PLATFORM_UNAVAILABLE",
                detail=f"Atlassian 5xx service unavailable ({status_code})",
                is_retryable=True,
            )
        return ClassifiedError(
            code="UNKNOWN",
            detail=f"Unclassified Atlassian status ({status_code})",
            is_retryable=False,
        )
