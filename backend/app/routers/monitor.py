"""
monitor.py — Read-Only Escalation Monitor Router
=================================================
Zero-disturbance: this router ONLY reads from the database.
No writes, no side effects, no interaction with agent logic.

Mount in main.py:
    from app.routers.monitor import router as monitor_router
    app.include_router(monitor_router)
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, Depends, HTTPException
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
from datetime import datetime
from app.auth import get_current_user
from app.database import get_db_connection

router = APIRouter(prefix="/api/v1/monitor", tags=["Escalation Monitor"])

DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@localhost:5432/email_intelligence")

# ── Response Schema ────────────────────────────────────────────────────────────

class EscalationRecord(BaseModel):
    id: int
    scheduling_status: Optional[str]
    urgency_score: Optional[float]
    summary: Optional[str]
    subject: Optional[str]
    sender_email: Optional[str]
    classification: Optional[str]
    created_at: Optional[datetime]

class EscalationsResponse(BaseModel):
    count: int
    escalations: List[EscalationRecord]

# ── Helper: read-only DB connection ───────────────────────────────────────────

def get_readonly_conn():
    """
    Opens a read-only connection by setting the transaction to READ ONLY.
    Completely isolated from any write operations.
    """
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    conn.set_session(readonly=True, autocommit=True)
    return conn

# ── Endpoint ───────────────────────────────────────────────────────────────────

@router.get("/escalations", response_model=EscalationsResponse)
def get_escalations(limit: int = 15, current_user: Dict[str, Any] = Depends(get_current_user)):
    """
    Returns the latest `limit` records from email_actions for the caller's organization, ordered by most recent.
    """
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100")

    org_id = str(current_user["organization_id"])
    try:
        conn = get_db_connection(org_id)
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT
                id,
                scheduling_status,
                created_at,
                COALESCE(payload->>'classification', 'Unknown')   AS classification,
                COALESCE(payload->>'sender_email', '')            AS sender_email,
                COALESCE(payload->>'subject', '')                 AS subject,
                COALESCE(
                    payload->'analysis'->>'summary',
                    payload->>'short_summary',
                    payload->>'content'
                )                                                 AS summary,
                COALESCE(
                    payload->>'urgency_score',
                    payload->'analysis'->>'urgency_score'
                )                                                 AS urgency_score
            FROM email_actions
            WHERE organization_id = %s
            ORDER BY id DESC
            LIMIT %s
            """,
            (org_id, limit)
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

    records = []
    for row in rows:
        try:
            score = float(row["urgency_score"]) if row["urgency_score"] is not None else None
        except (ValueError, TypeError):
            score = None

        records.append(EscalationRecord(
            id=row["id"],
            scheduling_status=row["scheduling_status"],
            urgency_score=score,
            summary=row["summary"],
            subject=row["subject"],
            sender_email=row["sender_email"],
            classification=row["classification"],
            created_at=row["created_at"],
        ))

    return EscalationsResponse(count=len(records), escalations=records)


@router.get("/health")
def monitor_health(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Quick health check — verifies DB connectivity without returning data."""
    try:
        conn = get_db_connection(str(current_user["organization_id"]))
        conn.close()
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"DB unreachable: {str(e)}")
