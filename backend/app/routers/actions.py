"""
Actions Router (Spec 03 §9)
===========================

Provides action request inspection endpoints:
- GET /api/v1/actions/{id}
Tenant-isolated: Returns 404 if not found or belongs to another organization.
"""

from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Depends, status
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection
from app.auth import get_current_user

router = APIRouter(prefix="/api/v1/actions", tags=["Actions"])


@router.get("/{action_id}")
def get_action_request(
    action_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Get the status, retry details, and external IDs of an action request.
    Owner-only (404 if not found or cross-tenant).
    """
    org_id = str(current_user.get("organization_id"))
    is_superadmin = bool(current_user.get("is_superadmin"))

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        if is_superadmin:
            cur.execute("""
                SELECT id, organization_id, user_id, capability, action, request_type,
                       status, attempt_count, error_code, external_ids,
                       next_attempt_at, queued_at, created_at, dispatched_at, completed_at
                  FROM action_requests
                 WHERE id = %s
            """, (action_id,))
        else:
            cur.execute("""
                SELECT id, organization_id, user_id, capability, action, request_type,
                       status, attempt_count, error_code, external_ids,
                       next_attempt_at, queued_at, created_at, dispatched_at, completed_at
                  FROM action_requests
                 WHERE id = %s AND organization_id = %s
            """, (action_id, org_id))

        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Action request not found")

        return {
            "id": str(row["id"]),
            "status": row["status"],
            "capability": row["capability"],
            "action": row["action"],
            "request_type": row["request_type"],
            "attempt_count": row["attempt_count"],
            "error_code": row["error_code"],
            "external_ids": row["external_ids"],
            "next_attempt_at": row["next_attempt_at"].isoformat() if row["next_attempt_at"] else None,
            "queued_at": row["queued_at"].isoformat() if row["queued_at"] else None,
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            "completed_at": row["completed_at"].isoformat() if row["completed_at"] else None,
        }
    finally:
        conn.close()
