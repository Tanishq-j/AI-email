"""Demo-mode session isolation and outbound safety controls (Spec: maileo_spec_demo_mode_and_llm_gateway.md)."""
import os
import json
import secrets
import psycopg2
from fastapi import APIRouter, Depends, Header, HTTPException
from app.auth import require_superadmin
from pydantic import BaseModel
from typing import Optional

from app.ai.gateway import call_llm_gateway

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


def _get_db():
    dsn = os.getenv("NEON_DATABASE_URL") or os.getenv("DATABASE_URL")
    return psycopg2.connect(dsn)


def _get_redis():
    try:
        import redis
        return redis.Redis.from_url((os.getenv("REDIS_URL") or "redis://localhost:6379/0"), decode_responses=True)
    except Exception:
        return None


def _allowlist_for(action: str) -> tuple[set[str], str]:
    gmail = (os.getenv("DEMO_GMAIL_ADDRESS") or "tcjexample@gmail.com")
    slack = (os.getenv("DEMO_SLACK_CHANNEL_ID") or "demo-channel")
    jira = (os.getenv("DEMO_JIRA_PROJECT_KEY") or "DEMO")
    if action in ("send_email", "create_event"):
        return {gmail}, gmail
    if action == "post_message":
        return {slack}, slack
    return {jira}, jira


class InboundRequest(BaseModel):
    kind: str = "inbound_email"
    sender: str
    subject: Optional[str] = None
    body: str


class OutboundRequest(BaseModel):
    action: str = "send_email"
    target: str
    subject: Optional[str] = None
    body: str
    require_approval: bool = False


class ApprovalDecision(BaseModel):
    decision: str  # "approved" | "denied"


@router.post("/session")
def create_demo_session():
    sid = secrets.token_urlsafe(24)
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM demo_sessions WHERE expires_at <= now()")
            cur.execute("INSERT INTO demo_sessions (demo_session_id) VALUES (%s) RETURNING expires_at", (sid,))
            expires_at = cur.fetchone()[0]
        conn.commit()
        return {"demo_session_id": sid, "expires_at": expires_at.isoformat()}
    finally:
        conn.close()


@router.post("/inbound")
def submit_demo_inbound(req: InboundRequest, x_demo_session_id: str = Header(...)):
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT sticky_provider FROM demo_sessions WHERE demo_session_id = %s AND expires_at > now()", (x_demo_session_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Invalid or expired demo session")
            sticky = row[0]
            cur.execute(
                "INSERT INTO demo_items (demo_session_id, kind, payload) VALUES (%s, %s, %s) RETURNING id",
                (x_demo_session_id, req.kind, json.dumps(req.model_dump())),
            )
            inbound_id = str(cur.fetchone()[0])
        conn.commit()

        prompt = f"Draft a concise professional reply to this message from {req.sender}.\nSubject: {req.subject or ''}\nBody: {req.body}"
        llm_res = call_llm_gateway(prompt, db_conn=conn, redis_client=_get_redis(), demo_session_id=x_demo_session_id, sticky_provider=sticky)

        with conn.cursor() as cur:
            cur.execute("UPDATE demo_sessions SET sticky_provider = %s, last_active_at = now() WHERE demo_session_id = %s", (llm_res["provider"], x_demo_session_id))
            cur.execute(
                "INSERT INTO demo_items (demo_session_id, kind, payload) VALUES (%s, 'draft', %s) RETURNING id",
                (x_demo_session_id, json.dumps({"inbound_id": inbound_id, "provider": llm_res["provider"], "model": llm_res["model"], "draft": llm_res["text"]})),
            )
            draft_id = str(cur.fetchone()[0])
        conn.commit()
        return {"inbound_id": inbound_id, "draft_id": draft_id, "provider": llm_res["provider"], "model": llm_res["model"], "draft": llm_res["text"]}
    finally:
        conn.close()


@router.get("/items")
def list_demo_items(x_demo_session_id: str = Header(...)):
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, kind, payload, status, created_at FROM demo_items WHERE demo_session_id = %s ORDER BY created_at DESC",
                (x_demo_session_id,),
            )
            rows = cur.fetchall()
        return [{"id": str(r[0]), "kind": r[1], "payload": r[2], "status": r[3], "created_at": r[4].isoformat()} for r in rows]
    finally:
        conn.close()


@router.post("/outbound")
def execute_demo_outbound(req: OutboundRequest, x_demo_session_id: str = Header(...)):
    allowed, catch_all = _allowlist_for(req.action)
    in_allowlist = req.target in allowed
    if in_allowlist:
        status, kind, effective_target = "sent", "outbound_action", req.target
    elif req.require_approval:
        status, kind, effective_target = "pending_approval", "approval_pending", req.target
    else:
        status, kind, effective_target = "redirected", "outbound_action", catch_all

    payload = {**req.model_dump(), "requested_target": req.target, "effective_target": effective_target}
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO demo_items (demo_session_id, kind, payload, status) VALUES (%s, %s, %s, %s) RETURNING id",
                (x_demo_session_id, kind, json.dumps(payload), status),
            )
            item_id = str(cur.fetchone()[0])
        conn.commit()
        return {"id": item_id, "status": status, "requested_target": req.target, "effective_target": effective_target}
    finally:
        conn.close()


@router.post("/approvals/{item_id}/decide")
def decide_demo_approval(item_id: str, body: ApprovalDecision, superadmin: dict = Depends(require_superadmin)):
    if body.decision not in ("approved", "denied"):
        raise HTTPException(status_code=400, detail="decision must be approved or denied")
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE demo_items SET status = %s WHERE id = %s AND status = 'pending_approval' RETURNING id", (body.decision, item_id))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Pending approval item not found")
        conn.commit()
        return {"id": item_id, "status": body.decision}
    finally:
        conn.close()


spec_router = APIRouter(prefix="/demo", tags=["demo-spec"])


def check_demo_outbound_allowlist(conn, channel: str, target: str) -> tuple[bool, str]:
    """Check target against demo_outbound_allowlist (60s Redis cache); return (allowed, catch_all_target)."""
    rc = _get_redis()
    cache_key = f"demo:allowlist:{channel}"
    rows = None
    if rc:
        try:
            cached = rc.get(cache_key)
            if cached:
                rows = json.loads(cached)
        except Exception:
            rows = None
    if rows is None:
        own_conn = conn is None
        db = _get_db() if own_conn else conn
        try:
            with db.cursor() as cur:
                cur.execute("SELECT target FROM demo_outbound_allowlist WHERE channel = %s", (channel,))
                rows = [r[0] for r in cur.fetchall()]
        finally:
            if own_conn:
                db.close()
        if rc:
            try:
                rc.setex(cache_key, 60, json.dumps(rows))
            except Exception:
                pass
    if target in rows:
        return True, target
    fallback = rows[0] if rows else _allowlist_for("send_email")[1]
    return False, fallback


class SimulateInboundBody(BaseModel):
    channel: str = "email"
    sender: str = "visitor@example.com"
    subject: Optional[str] = "Demo inquiry"
    body: str


@spec_router.post("/session")
def create_spec_demo_session():
    token = secrets.token_urlsafe(24)
    ttl_min = int((os.getenv("DEMO_SESSION_TTL_MINUTES") or "120"))
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE demo_sessions SET status = 'purged' WHERE expires_at <= now() AND status = 'active'")
            cur.execute("SELECT id FROM organizations LIMIT 1")
            org_row = cur.fetchone()
            org_id = str(org_row[0]) if org_row else None
            cur.execute(
                """
                INSERT INTO demo_sessions (demo_session_id, session_token, organization_id, expires_at, status)
                VALUES (%s, %s, %s, now() + (%s || ' minutes')::interval, 'active')
                RETURNING id, expires_at
                """,
                (token, token, org_id, str(ttl_min)),
            )
            sid, expires_at = cur.fetchone()
        conn.commit()
        return {"session_id": str(sid), "session_token": token, "expires_at": expires_at.isoformat()}
    finally:
        conn.close()


@spec_router.post("/{session_token}/simulate-inbound")
def simulate_spec_inbound(session_token: str, req: SimulateInboundBody):
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, organization_id FROM demo_sessions WHERE session_token = %s AND status = 'active' AND expires_at > now()",
                (session_token,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Invalid or expired demo session")
            sid, org_id = str(row[0]), str(row[1]) if row[1] else None
            ext_id = f"demo-{secrets.token_hex(8)}"
            cur.execute("SELECT id FROM platform_connections LIMIT 1")
            conn_row = cur.fetchone()
            conn_id = str(conn_row[0]) if conn_row else None
            if not conn_id:
                cur.execute(
                    "INSERT INTO platform_connections (organization_id, platform, status) VALUES (%s, 'gmail', 'active') RETURNING id",
                    (org_id,),
                )
                conn_id = str(cur.fetchone()[0])
            cur.execute(
                """
                INSERT INTO ingested_messages (connection_id, gmail_message_id, organization_id, status, demo_session_id)
                VALUES (%s, %s, %s, 'queued', %s)
                RETURNING gmail_message_id
                """,
                (conn_id, ext_id, org_id, sid),
            )
            item_id = str(cur.fetchone()[0])
        conn.commit()
    finally:
        conn.close()

    try:
        from app.queue.tasks.pipeline import process_email
        process_email.delay(item_id, org_id)
        queued = True
    except Exception:
        queued = False

    return {"item_id": item_id, "demo_session_id": sid, "queued": queued}


@spec_router.get("/{session_token}/activity")
def get_spec_demo_activity(session_token: str):
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM demo_sessions WHERE session_token = %s AND status = 'active' AND expires_at > now()",
                (session_token,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Invalid or expired demo session")
            sid = str(row[0])
            cur.execute("SELECT gmail_message_id, status, created_at FROM ingested_messages WHERE demo_session_id = %s ORDER BY created_at DESC", (sid,))
            inbound = [{"id": str(r[0]), "status": r[1], "created_at": r[2].isoformat()} for r in cur.fetchall()]
            cur.execute("SELECT id, status, created_at FROM draft_replies WHERE demo_session_id = %s ORDER BY created_at DESC", (sid,))
            drafts = [{"id": str(r[0]), "status": r[1], "created_at": r[2].isoformat()} for r in cur.fetchall()]
            cur.execute("SELECT id, status, created_at FROM action_requests WHERE demo_session_id = %s ORDER BY created_at DESC", (sid,))
            actions = [{"id": str(r[0]), "status": r[1], "created_at": r[2].isoformat()} for r in cur.fetchall()]
        return {"demo_session_id": sid, "inbound": inbound, "drafts": drafts, "actions": actions}
    finally:
        conn.close()


@spec_router.post("/{session_token}/outbound")
def execute_spec_demo_outbound(session_token: str, req: OutboundRequest):
    conn = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, organization_id FROM demo_sessions WHERE session_token = %s AND status = 'active' AND expires_at > now()",
                (session_token,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Invalid or expired demo session")
            sid, org_id = str(row[0]), str(row[1]) if row[1] else None
            cur.execute("SELECT id FROM users WHERE organization_id = %s LIMIT 1", (org_id,))
            u_row = cur.fetchone()
            demo_user_id = str(u_row[0]) if u_row else None
            if not demo_user_id:
                demo_user_id = str(__import__("uuid").uuid4())
                cur.execute(
                    "INSERT INTO users (id, organization_id, email, role, status) VALUES (%s, %s, %s, 'member', 'active') ON CONFLICT DO NOTHING",
                    (demo_user_id, org_id, f"demo-{org_id[:8]}@demo.local"),
                )
            channel = "email" if req.action in ("send_email", "create_event") else ("slack" if req.action == "post_message" else "jira")
            allowed, catch_all = check_demo_outbound_allowlist(conn, channel, req.target)
            status = "succeeded" if allowed else ("pending" if req.require_approval else "redirected")
            db_status = "blocked" if status == "redirected" else status
            err_code = "DEMO_ALLOWLIST_REDIRECTED" if status == "redirected" else None
            effective_target = req.target if (allowed or req.require_approval) else catch_all
            item_id = str(__import__("uuid").uuid4())
            cur.execute(
                """
                INSERT INTO action_requests (id, organization_id, user_id, capability, action, request_type, idempotency_key, status, error_code, demo_session_id)
                VALUES (%s, %s, %s, %s, %s, 'EXECUTE', %s, %s, %s, %s)
                """,
                (item_id, org_id, demo_user_id, channel, req.action, f"demo-{item_id}", db_status, err_code, sid),
            )
        conn.commit()
        return {"id": item_id, "status": status, "requested_target": req.target, "effective_target": effective_target}
    finally:
        conn.close()
