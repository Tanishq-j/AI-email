"""
Audit Log Service & Allowlist (Spec 05 §3)
===========================================

Centralized append-only audit trail for security-critical actions:
- Strict per-action allowlists for metadata keys.
- Guaranteed rejection/scrubbing of sensitive content keys (tokens, bodies, secrets).
- Writes to append-only audit_log table.
"""

import os
import json
import uuid
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.database import get_db_connection, get_system_connection, get_current_tenant_org
from app.auth import get_current_user, require_superadmin

logger = logging.getLogger("maileo.audit")

router = APIRouter(prefix="/api/v1/admin/audit", tags=["Admin Audit Log"])

# Forbidden key patterns (never allowed in metadata under any circumstances)
FORBIDDEN_KEY_PATTERNS = {"token", "body", "content", "text", "secret", "password", "key", "raw", "payload", "prompt"}

# Per-action allowlists (Spec 05 §3.2, §3.3)
METADATA_ALLOWLIST: Dict[str, set] = {
    "auth.login": {"email", "method"},
    "auth.login_denied": {"email", "reason"},
    "signup.requested": {"email", "full_name"},
    "signup.approved": {"email", "organization_id", "role"},
    "signup.rejected": {"email", "reason"},
    "signup.reset": {"email"},
    "user.suspended": {"user_id", "reason"},
    "user.unsuspended": {"user_id"},
    "connection.connected": {"platform", "scope", "account_id"},
    "connection.reconnected": {"platform", "scope"},
    "connection.disconnected": {"platform", "scope"},
    "connection.settings_changed": {"setting", "old_value", "new_value"},
    "connection.needs_reconnect": {"platform", "reason"},
    "connection.provisioning_failed": {"platform", "error"},
    "draft.approved": {"draft_id", "email_action_id"},
    "draft.edited": {"draft_id", "char_diff"},
    "draft.rejected": {"draft_id", "reason"},
    "action.resolved": {"action_id", "resolution"},
    "org.data_deletion_requested": {"mode", "confirm_name"},
    "org.data_deletion_completed": {"mode", "deleted_counts"},
    "retention.purged": {"table", "count", "days"},
    "admin.task_failure_resolved": {"failure_id", "task_name"},
    "admin.task_failure_requeued": {"failure_id", "task_name"},
    "llm.provider_disabled": {"provider", "reason"},
    # Context Store Actions (Spec 04 §11)
    "context.source_enabled": {"source_type", "visibility", "external_id"},
    "context.source_disabled": {"source_id"},
    "context.source_removed": {"source_id"},
    "context.document_uploaded": {"filename", "size_bytes", "source_type"},
    "context.document_deleted": {"document_id"},
    "context.gmail_setting_toggled": {"enabled"},
    "context.gmail_purged": {"purged_count"},
}


def sanitize_metadata(action: str, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Filters metadata against per-action allowlists and scrubs sensitive keys."""
    if not metadata or not isinstance(metadata, dict):
        return {}

    allowed_keys = METADATA_ALLOWLIST.get(action, set())
    clean_meta = {}
    for k, v in metadata.items():
        k_lower = k.lower()
        if any(f in k_lower for f in FORBIDDEN_KEY_PATTERNS):
            continue
        if k in allowed_keys:
            # Simple serializable types only
            if isinstance(v, (str, int, float, bool, list, dict)) or v is None:
                clean_meta[k] = v

    return clean_meta


def audit(
    *,
    actor_type: str,                     # 'user', 'superadmin', 'system'
    action: str,                         # e.g. 'auth.login'
    actor_user_id: Optional[str] = None,
    organization_id: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    outcome: str = "success",            # 'success', 'denied', 'failed'
    metadata: Optional[Dict[str, Any]] = None,
    request_id: Optional[str] = None,
) -> Optional[int]:
    """
    Writes an append-only audit record into audit_log.
    Uses system pool for platform-level events (org_id is None) and app pool otherwise.
    """
    cleaned_meta = sanitize_metadata(action, metadata)
    org_id = organization_id or get_current_tenant_org()

    # Platform-level events use system connection; tenant events use standard connection
    conn = get_system_connection() if not org_id else get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO audit_log (
                organization_id, actor_user_id, actor_type, action,
                target_type, target_id, outcome, metadata, request_id, created_at
            ) VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s, now()
            ) RETURNING id;
        """, (
            org_id,
            actor_user_id,
            actor_type,
            action,
            target_type,
            target_id,
            outcome,
            json.dumps(cleaned_meta),
            request_id
        ))
        row = cur.fetchone()
        if hasattr(conn, "commit"):
            conn.commit()
        return row[0] if row else None
    except Exception as e:
        logger.error(f"[Audit] Failed to write audit row for action={action}: {e}")
        return None
    finally:
        conn.close()


# ── Superadmin Audit Log Query Endpoint ───────────────────────────────────────

@router.get("")
def list_audit_events(
    organization_id: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    actor_type: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    cursor: Optional[int] = Query(None, description="Last seen audit ID for pagination"),
    current_user: Dict[str, Any] = Depends(require_superadmin)
):
    """
    Superadmin endpoint: lists audit logs with optional filters and cursor pagination.
    Uses system pool to view cross-organization platform audit trails.
    """
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        query = ["SELECT id, organization_id, actor_user_id, actor_type, action, target_type, target_id, outcome, metadata, request_id, created_at FROM audit_log WHERE 1=1"]
        params: List[Any] = []

        if organization_id:
            query.append("AND organization_id = %s")
            params.append(organization_id)
        if action:
            query.append("AND action = %s")
            params.append(action)
        if actor_type:
            query.append("AND actor_type = %s")
            params.append(actor_type)
        if outcome:
            query.append("AND outcome = %s")
            params.append(outcome)
        if cursor:
            query.append("AND id < %s")
            params.append(cursor)

        query.append("ORDER BY id DESC LIMIT %s")
        params.append(limit)

        cur.execute(" ".join(query), params)
        rows = cur.fetchall()

        events = []
        for r in rows:
            events.append({
                "id": r[0],
                "organization_id": str(r[1]) if r[1] else None,
                "actor_user_id": str(r[2]) if r[2] else None,
                "actor_type": r[3],
                "action": r[4],
                "target_type": r[5],
                "target_id": r[6],
                "outcome": r[7],
                "metadata": r[8] if isinstance(r[8], dict) else json.loads(r[8] or "{}"),
                "request_id": str(r[9]) if r[9] else None,
                "created_at": r[10].isoformat() if hasattr(r[10], "isoformat") else str(r[10])
            })

        next_cursor = events[-1]["id"] if len(events) == limit else None
        return {
            "events": events,
            "next_cursor": next_cursor
        }
    finally:
        conn.close()
