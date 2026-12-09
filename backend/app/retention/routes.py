"""
Organization Data Deletion Endpoints (Spec 05 §5.3)
===================================================

Allows organization owners or superadmins to request on-demand deletion:
- mode: 'content_only' (purges emails, drafts, context, actions, keeps users/org)
- mode: 'full' (purges all org data, removes users, creates tombstone row)
- Audit log records retained for compliance until AUDIT_RETENTION_DAYS.
"""

import uuid
from typing import Dict, Any, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status

from app.auth import get_current_user
from app.audit import audit
from app.retention.service import execute_org_data_deletion, _DELETION_JOBS

router = APIRouter(prefix="/api/v1/org", tags=["Organization Data Deletion"])


class DataDeletionRequest(BaseModel):
    mode: str  # 'content_only' | 'full'
    confirm: str  # must match org name


@router.post("/data-deletion")
def request_org_data_deletion(
    req: DataDeletionRequest,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Initiates asynchronous organization data deletion.
    Requires role='owner' or superadmin.
    """
    user_role = current_user.get("role")
    is_super = current_user.get("is_superadmin", False)
    org_id = str(current_user["organization_id"])
    org_name = current_user.get("org_name", "")

    if user_role != "owner" and not is_super:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization owners or platform superadmins may request data deletion."
        )

    if req.mode not in ("content_only", "full"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid mode. Must be 'content_only' or 'full'."
        )

    # Require explicit confirmation matching the organization name
    if req.confirm.strip().lower() != org_name.strip().lower() and not is_super:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Confirmation mismatch. Please enter the exact organization name '{org_name}' to confirm."
        )

    job_id = str(uuid.uuid4())
    _DELETION_JOBS[job_id] = {
        "job_id": job_id,
        "organization_id": org_id,
        "mode": req.mode,
        "status": "pending",
        "requested_by": current_user["id"],
        "created_at": None,
        "completed_at": None,
        "deleted_counts": {}
    }

    # Record audit entry
    audit(
        actor_type="user" if not is_super else "superadmin",
        actor_user_id=current_user["id"],
        action="org.data_deletion_requested",
        organization_id=org_id,
        outcome="success",
        metadata={"mode": req.mode, "confirm_name": req.confirm}
    )

    # Execute deletion task in background
    background_tasks.add_task(execute_org_data_deletion, job_id, org_id, req.mode)

    return {
        "deletion_request_id": job_id,
        "status": "accepted",
        "mode": req.mode,
        "message": f"Organization data deletion ({req.mode}) queued for processing."
    }


@router.get("/data-deletion/{job_id}")
def get_data_deletion_status(
    job_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Returns status and deleted counts for a deletion request."""
    job = _DELETION_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Deletion job not found")

    is_super = current_user.get("is_superadmin", False)
    if str(job["organization_id"]) != str(current_user["organization_id"]) and not is_super:
        raise HTTPException(status_code=403, detail="Forbidden")

    return job
