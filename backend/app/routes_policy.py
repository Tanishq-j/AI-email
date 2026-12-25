"""
Route Policy Registry & Classification (Spec 05 §8.1)
======================================================

Classifies every FastAPI endpoint into one of 5 strict security tiers:
1. 'public': Publicly accessible (e.g., liveness health check, OAuth callback, signup request).
2. 'authenticated_self': Authenticated user acting strictly on their own profile/identity.
3. 'org_scoped': Tenant-scoped operations enforced by organization context and RLS.
4. 'admin_superadmin': Superadmin-only platform operations (requires require_superadmin).
5. 'webhook': Signature-verified external webhook receiver (Slack HMAC, Jira token hash).

A guard test (test_route_policy_completeness) verifies that 100% of routes are registered
and that their declared security class matches their dependencies.
"""

from typing import Dict, List, Tuple, Any
from fastapi import FastAPI

# Comprehensive mapping of (METHOD, PATH) -> security class
ROUTE_POLICY: Dict[Tuple[str, str], str] = {
    # ── 1. Public Routes ────────────────────────────────────────────────────────
    ("GET", "/"): "public",
    ("GET", "/health"): "public",
    ("GET", "/health/ready"): "public",
    ("GET", "/openapi.json"): "public",
    ("GET", "/docs"): "public",
    ("GET", "/docs/oauth2-redirect"): "public",
    ("GET", "/redoc"): "public",
    ("POST", "/auth/google/login"): "public",
    ("POST", "/auth/dev-session"): "public",
    ("GET", "/auth/signup/status"): "public",
    ("GET", "/api/v1/signup/status"): "public",
    ("POST", "/auth/refresh"): "public",
    ("GET", "/api/v1/oauth/callback/{platform}"): "public",
    ("GET", "/api/v1/auth/google/url"): "public",
    ("GET", "/api/v1/auth/google/callback"): "public",
    ("POST", "/api/v1/auth/refresh"): "public",
    ("POST", "/api/v1/auth/signup-request"): "public",
    ("GET", "/api/v1/auth/signup-status"): "public",
    ("GET", "/api/v1/config/public"): "public",

    # ── 2. Authenticated Self Routes ────────────────────────────────────────────
    ("GET", "/api/v1/users/me"): "authenticated_self",
    ("GET", "/auth/me"): "authenticated_self",
    ("POST", "/auth/logout"): "authenticated_self",
    ("POST", "/api/v1/auth/logout"): "authenticated_self",
    ("GET", "/user-profile"): "authenticated_self",
    ("POST", "/user-profile"): "authenticated_self",
    ("GET", "/api/v1/context/settings/gmail"): "authenticated_self",
    ("PUT", "/api/v1/context/settings/gmail"): "authenticated_self",
    ("DELETE", "/api/v1/context/settings/gmail/purge"): "authenticated_self",

    # ── 3. Org Scoped Routes ────────────────────────────────────────────────────
    ("GET", "/drafts"): "org_scoped",
    ("POST", "/drafts"): "org_scoped",
    ("GET", "/drafts/{draft_id}"): "org_scoped",
    ("PUT", "/drafts/{draft_id}"): "org_scoped",
    ("DELETE", "/drafts/{draft_id}"): "org_scoped",
    ("POST", "/execute-draft/{draft_id}"): "org_scoped",
    ("GET", "/process-email"): "org_scoped",
    ("POST", "/process-email"): "org_scoped",
    ("GET", "/scheduled-emails"): "org_scoped",
    ("PUT", "/email-actions/{id}/scheduling"): "org_scoped",
    ("PATCH", "/email-actions/{id}/set-time"): "org_scoped",
    ("PATCH", "/email-actions/{id}/confirm"): "org_scoped",
    ("PUT", "/email-actions/{id}/ignore"): "org_scoped",
    ("POST", "/chat-assistant"): "org_scoped",
    ("GET", "/api/v1/monitor/health"): "org_scoped",
    ("GET", "/api/v1/monitor/escalations"): "org_scoped",
    ("GET", "/api/v1/connections"): "org_scoped",
    ("GET", "/api/v1/connections/authorize"): "org_scoped",
    ("POST", "/api/v1/connections/{platform}/authorize"): "org_scoped",
    ("GET", "/api/v1/connections/callback"): "org_scoped",
    ("DELETE", "/api/v1/connections/{id}"): "org_scoped",
    ("PATCH", "/api/v1/connections/{id}"): "org_scoped",
    ("POST", "/api/v1/connections/{id}/disconnect"): "org_scoped",
    ("POST", "/api/v1/connections/{id}/retry-provisioning"): "org_scoped",
    ("POST", "/api/v1/connections/{id}/test"): "org_scoped",
    ("PUT", "/api/v1/connections/{id}/settings"): "org_scoped",
    ("POST", "/api/v1/connections/{id}/reconnect"): "org_scoped",
    ("GET", "/api/v1/connections/{id}/slack/channels"): "org_scoped",
    ("GET", "/api/v1/connections/{id}/jira/projects"): "org_scoped",
    ("GET", "/api/v1/actions/{action_id}"): "org_scoped",
    ("POST", "/api/v1/actions/{id}/resolve"): "org_scoped",
    ("POST", "/api/v1/projects"): "org_scoped",
    ("GET", "/api/v1/projects"): "org_scoped",
    ("GET", "/api/v1/projects/{project_id}"): "org_scoped",
    ("GET", "/api/v1/tasks"): "org_scoped",
    ("PATCH", "/api/v1/tasks/{task_id}"): "org_scoped",
    ("GET", "/api/v1/schedule-items"): "org_scoped",
    ("GET", "/api/v1/context/sources"): "org_scoped",
    ("POST", "/api/v1/context/sources"): "org_scoped",
    ("PATCH", "/api/v1/context/sources/{source_id}"): "org_scoped",
    ("DELETE", "/api/v1/context/sources/{source_id}"): "org_scoped",
    ("GET", "/api/v1/context/documents"): "org_scoped",
    ("POST", "/api/v1/context/documents/upload"): "org_scoped",
    ("POST", "/api/v1/context/uploads"): "org_scoped",
    ("GET", "/api/v1/context/documents/{doc_id}"): "org_scoped",
    ("DELETE", "/api/v1/context/documents/{doc_id}"): "org_scoped",
    ("POST", "/api/v1/context/search"): "org_scoped",
    ("POST", "/api/v1/org/data-deletion"): "org_scoped",
    ("GET", "/api/v1/org/data-deletion/{job_id}"): "org_scoped",

    # ── 4. Admin Superadmin Routes ──────────────────────────────────────────────
    ("GET", "/api/v1/admin/signup-requests"): "admin_superadmin",
    ("POST", "/api/v1/admin/signup-requests/{id}/approve"): "admin_superadmin",
    ("POST", "/api/v1/admin/signup-requests/{id}/reject"): "admin_superadmin",
    ("POST", "/api/v1/admin/signup-requests/{id}/reset"): "admin_superadmin",
    ("POST", "/api/v1/admin/signup-requests/{request_id}/approve"): "admin_superadmin",
    ("POST", "/api/v1/admin/signup-requests/{request_id}/reject"): "admin_superadmin",
    ("POST", "/api/v1/admin/signup-requests/{request_id}/reset"): "admin_superadmin",
    ("GET", "/api/v1/admin/users"): "admin_superadmin",
    ("POST", "/api/v1/admin/users/{id}/suspend"): "admin_superadmin",
    ("POST", "/api/v1/admin/users/{id}/unsuspend"): "admin_superadmin",
    ("POST", "/api/v1/admin/users/{user_id}/suspend"): "admin_superadmin",
    ("POST", "/api/v1/admin/users/{user_id}/unsuspend"): "admin_superadmin",
    ("GET", "/api/v1/admin/queue"): "admin_superadmin",
    ("POST", "/api/v1/admin/queue/{failure_id}/resolve"): "admin_superadmin",
    ("POST", "/api/v1/admin/queue/{failure_id}/requeue"): "admin_superadmin",
    ("POST", "/api/v1/admin/task-failures/{failure_id}/resolve"): "admin_superadmin",
    ("POST", "/api/v1/admin/task-failures/{failure_id}/requeue"): "admin_superadmin",
    ("GET", "/api/v1/admin/llm-usage"): "admin_superadmin",
    ("GET", "/api/v1/admin/context"): "admin_superadmin",
    ("GET", "/api/v1/admin/audit"): "admin_superadmin",
    ("GET", "/api/v1/admin/health"): "admin_superadmin",
    ("GET", "/api/v1/admin/system"): "admin_superadmin",

    # ── 5. Webhook Routes (Signature / Token Hash Protected) ────────────────────
    ("POST", "/webhooks/slack/events"): "webhook",
    ("POST", "/webhooks/jira/{token}"): "webhook",
    ("POST", "/api/v1/webhooks/slack/events"): "webhook",
    ("POST", "/api/v1/webhooks/jira/{token}"): "webhook",

    # ── 6. Notification Channels & Escalation Routes (Spec 02b) ─────────────────
    ("GET", "/ack/{token}"): "public",
    ("GET", "/api/v1/ack/{token}"): "public",

    # ── 7. Demo-Mode Routes ─────────────────────────────────────────────────────
    ("POST", "/demo/session"): "public",
    ("POST", "/demo/{session_token}/simulate-inbound"): "public",
    ("GET", "/demo/{session_token}/activity"): "public",
    ("POST", "/demo/{session_token}/outbound"): "public",
    ("POST", "/api/v1/meetings/lifecycle"): "authenticated",
    ("GET", "/api/v1/notifications/contacts"): "authenticated_self",
    ("POST", "/api/v1/notifications/contacts"): "authenticated_self",
    ("POST", "/api/v1/notifications/contacts/{contact_id}/verify"): "authenticated_self",
    ("DELETE", "/api/v1/notifications/contacts/{contact_id}"): "authenticated_self",
    ("GET", "/api/v1/notifications/preferences"): "authenticated_self",
    ("PUT", "/api/v1/notifications/preferences"): "authenticated_self",
    ("GET", "/api/v1/notifications/escalation-policies"): "org_scoped",
    ("PUT", "/api/v1/notifications/escalation-policies/{level}"): "org_scoped",
    ("GET", "/api/v1/notifications/alerts"): "authenticated_self",
    ("POST", "/api/v1/notifications/alerts/{alert_id}/acknowledge"): "authenticated_self",
    ("POST", "/api/v1/notifications/test-alert"): "authenticated_self",
    ("POST", "/api/v1/webhooks/telegram/{path_secret}"): "webhook",
    ("POST", "/api/v1/webhooks/twilio/status"): "webhook",
}


def get_all_app_routes(app: FastAPI) -> List[Dict[str, Any]]:
    """Recursively traverses FastAPI routes and included routers to extract all endpoints."""
    routes = []

    def _collect(route_list, prefix=""):
        for r in route_list:
            if hasattr(r, "original_router") and hasattr(r, "include_context"):
                # FastApi _IncludedRouter
                sub_prefix = prefix + (getattr(r.include_context, "prefix", "") or "")
                _collect(r.original_router.routes, sub_prefix)
            elif hasattr(r, "routes"):
                sub_prefix = prefix + (getattr(r, "prefix", "") or "")
                _collect(r.routes, sub_prefix)
            elif hasattr(r, "path") and hasattr(r, "methods"):
                full_path = prefix + r.path
                # Normalize double slashes
                full_path = full_path.replace("//", "/")
                for method in r.methods:
                    if method not in ("HEAD", "OPTIONS"):
                        routes.append({
                            "method": method,
                            "path": full_path,
                            "endpoint": r.endpoint,
                            "dependencies": getattr(r, "dependencies", [])
                        })

    _collect(app.routes)
    return routes
