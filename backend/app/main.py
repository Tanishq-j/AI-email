from fastapi import FastAPI, BackgroundTasks, Request, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
from fastapi.middleware.cors import CORSMiddleware
import psycopg2
from psycopg2.extras import RealDictCursor
import os
import json
import time

from app.graph import graph_app
from app.agent_state import GraphState
from app.vision_parser import parse_vision_analysis, format_vision_card
from app.routers.monitor import router as monitor_router
from app.auth_routes import router as auth_router
from app.admin_routes import router as admin_router
from app.routers.connections import router as connections_router
from app.routers.actions import router as actions_router
from app.context.routes import router as context_router, webhook_router
from app.audit import router as audit_router
from app.retention.routes import router as retention_router
from app.routers.notifications import router as notifications_router
from app.routers.notifications import router as notifications_router, acknowledge_signed_token
from app.routers.projects import router as projects_router
from app.middleware import SecurityAndCorrelationMiddleware
from app.broker.encryption import encrypt_content, decrypt_content, encrypt_token, decrypt_token
from app.ingestion import process_incoming_email, start_gmail_poller, stop_gmail_poller
from app.database import get_db_connection
from app.auth import get_current_user, get_organization_id, require_superadmin
from app.audit import audit
from dotenv import load_dotenv

load_dotenv() # Load variables from .env

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    queue_enabled = (os.getenv("QUEUE_ENABLED") or "true").lower() in ("true", "1", "yes")
    pipeline_mode = (os.getenv("PIPELINE_EXECUTION_MODE") or "queue").lower()
    if not queue_enabled or pipeline_mode == "inline":
        print("[Startup] Notice: QUEUE_ENABLED=false or PIPELINE_EXECUTION_MODE=inline. Running in rollback mode with in-process scheduler.")
        try:
            start_gmail_poller()
        except Exception as e:
            print(f"[Startup] In-process Gmail poller start notice: {e}")
    else:
        print("[Startup] Celery queue active. In-process APScheduler disabled per Spec 03 §6.")
    yield
    try:
        stop_gmail_poller()
    except Exception as e:
        print(f"[Shutdown] Gmail poller stop notice: {e}")


app = FastAPI(title="Smart Email Assistant Gateway", version="1.0.0", lifespan=lifespan)

# Configure CORS from FRONTEND_URL (comma-separated) with local dev fallback
_cors_origins = [
    u.strip()
    for u in (os.getenv("FRONTEND_URL") or "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if u.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityAndCorrelationMiddleware)

# --- Isolated read-only monitor router (zero disturbance to agent logic) ---
app.include_router(monitor_router)

# --- Authentication router (Google OAuth sign-in) ---
app.include_router(auth_router)

# --- Superadmin router (Spec 01a) ---
app.include_router(admin_router)

# --- Platform Connections router (Spec 02) ---
app.include_router(connections_router)

# --- Actions router (Spec 03) ---
app.include_router(actions_router)

# --- Context Store & Retrieval router (Spec 04) ---
app.include_router(context_router)
app.include_router(webhook_router)

# --- Audit & Retention routers (Spec 05) ---
app.include_router(audit_router)
app.include_router(retention_router)

# --- Notification Channels router (Spec 02b) ---
app.include_router(notifications_router)
app.include_router(projects_router)
from app.demo_routes import spec_router as demo_spec_router
app.include_router(demo_spec_router)


@app.post("/api/v1/meetings/lifecycle")
def meeting_lifecycle(payload: dict, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Authenticated meeting lifecycle endpoint replacing legacy n8n webhook."""
    action = payload.get("action")
    email_action_id = payload.get("email_action_id")
    if action not in ("confirm", "cancel", "reschedule") or not email_action_id:
        raise HTTPException(status_code=400, detail="Valid action and email_action_id required")
    org_id = current_user["organization_id"]
    with get_db_connection(org_id) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE email_actions SET status = %s WHERE id = %s AND organization_id = %s RETURNING id",
                (f"meeting_{action}", email_action_id, org_id),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Email action not found")
        conn.commit()
    return {"status": "updated", "executor": "direct", "action": action, "email_action_id": email_action_id}

@app.get("/ack/{token}")
def ack_shortcut(token: str):
    return acknowledge_signed_token(token)

# --- Health check endpoint (no auth required) ---
@app.get("/")
@app.get("/health")
async def health_check():
    """Liveness probe: returns status ok with no dependencies."""
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready():
    """Readiness probe (Spec 05 §6.5): verifies database, redis, and workers."""
    errors = []
    # 1. DB check
    try:
        from app.database import get_system_connection
        conn = get_system_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        conn.close()
    except Exception as e:
        errors.append(f"database: {e}")

    # 2. Redis check
    try:
        from app.database import get_redis_client
        r = get_redis_client()
        if r:
            r.ping()
        else:
            errors.append("redis: client unavailable")
    except Exception as e:
        errors.append(f"redis: {e}")

    if errors:
        return JSONResponse(status_code=503, content={"status": "degraded", "errors": errors})
    return {"status": "ok"}


@app.get("/api/v1/admin/health")
def admin_health_detail(current_user: Dict[str, Any] = Depends(require_superadmin)):
    """Superadmin detailed health endpoint (Spec 05 §6.5)."""
    from app.database import get_system_connection, get_redis_client
    db_ok = False
    redis_ok = False
    worker_alive = False
    try:
        conn = get_system_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        conn.close()
        db_ok = True
    except Exception:
        pass

    try:
        r = get_redis_client()
        if r:
            r.ping()
            redis_ok = True
            worker_alive = bool(r.get("worker:heartbeat"))
    except Exception:
        pass

    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "database": "connected" if db_ok else "unreachable",
        "redis": "connected" if redis_ok else "unreachable",
        "worker_alive": worker_alive,
        "queue_mode": (os.getenv("PIPELINE_EXECUTION_MODE") or "queue")
    }

redis_client = None
try:
    import redis
    redis_client = redis.from_url((os.getenv("REDIS_URL") or "redis://localhost:6379/0"), decode_responses=True)
except Exception as e:
    print(f"Redis connection error: {e}")

DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@127.0.0.1:5432/email_intelligence")
print(f"DATABASE_ID: {DATABASE_URL}")

class EmailInput(BaseModel):
    sender_email: str
    subject: str
    content: str
    is_1on1: bool = False
    attachment_analysis: str = ""
    received_at: str | None = None

@app.post("/process-email")
def process_email_endpoint(email: EmailInput, background_tasks: BackgroundTasks):
    """
    Receives raw email data (e.g. from n8n legacy webhook or test), delegates
    to the service function process_incoming_email, and returns the result (Spec 02 §12.3).
    """
    conn = get_db_connection()
    default_org_id = None
    default_user_id = None
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT id FROM organizations WHERE slug = 'default' LIMIT 1")
        org_row = cur.fetchone()
        default_org_id = org_row["id"] if org_row else None

        cur.execute("SELECT id FROM users ORDER BY created_at ASC LIMIT 1")
        user_row = cur.fetchone()
        default_user_id = user_row["id"] if user_row else None
    finally:
        conn.close()

    result = process_incoming_email(
        str(default_user_id) if default_user_id else "",
        str(default_org_id) if default_org_id else "",
        None,
        email.model_dump()
    )

    return result

@app.get("/process-email")
def get_processed_emails(organization_id: str = Depends(get_organization_id)):
    """
    Fetches the last 50 processed emails from the email_actions table for the Dashboard.
    Now scoped to the authenticated user's organization.
    """
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            "SELECT * FROM email_actions WHERE organization_id = %s ORDER BY COALESCE(email_received_at, created_at) DESC LIMIT 100",
            (organization_id,)
        )
        rows = cursor.fetchall()
        
        # Format for dashboard
        formatted_emails = []
        for row in rows:
            try:
                p = row['payload']
                if not p or not isinstance(p, dict):
                    continue
                attachment_analysis = p.get('attachment_analysis', '')
                
                vision_data = None
                if attachment_analysis and attachment_analysis.lower() not in ['no attachment', 'none', '']:
                    parsed = parse_vision_analysis(attachment_analysis)
                    vision_data = format_vision_card(parsed)
                
                # Safe timestamp logic
                ts = None
                try:
                    raw_received = row.get('email_received_at')
                    raw_created = row.get('created_at')
                    if raw_received and hasattr(raw_received, 'isoformat'):
                        ts = raw_received.isoformat()
                    elif raw_created and hasattr(raw_created, 'isoformat'):
                        ts = raw_created.isoformat()
                except:
                    pass

                formatted_emails.append({
                    "id": row['id'],
                    "sender_email": p.get('sender_email', 'unknown@corp.com'),
                    "subject": p.get('subject', 'No Subject'),
                    "content": p.get('content', ''),
                    "classification": p.get('classification', 'FYI_Read'),
                    "attachment_analysis": attachment_analysis,
                    "vision_data": vision_data,
                    "urgency_score": p.get('urgency_score', 0),
                    "suggested_draft": p.get('suggested_draft', ''),
                    "intelligence_reasoning": p.get('intelligence_reasoning', ''),
                    "timestamp": ts,
                    "processing_status": row.get('processing_status') or 'done',
                    "processing_error": row.get('processing_error'),
                    "degraded": bool(row.get('degraded') or p.get('degraded', False)),
                    "llm_provider": row.get('llm_provider') or p.get('llm_provider'),
                    "llm_model": row.get('llm_model') or p.get('llm_model'),
                    "prompt_version": row.get('prompt_version') or p.get('prompt_version'),
                    "context_refs": row.get('context_refs') or [],
                    "context_status": row.get('context_status') or 'none',
                })
            except Exception as row_err:
                print(f"Error processing row {row.get('id')}: {row_err}")
                continue
                
        return {"emails": formatted_emails}
    except Exception as e:
        print(f"DB Fetch Error: {e}")
        return {"emails": [], "debug_error": str(e)}
    finally:
        if 'conn' in locals(): conn.close()
# ── DRAFTS & SCHEDULING ──────────────────────────────────────
class DraftCreate(BaseModel):
    email_action_id: int | None = None
    content: str
    recipient: str
    subject: str
    type: str
    tags: List[str] = []
    reasoning: str | None = None
    suggested_slots: List[str] = []

class DraftUpdate(BaseModel):
    content: str

class SchedulingUpdate(BaseModel):
    status: str
    scheduled_time: str | None = None

@app.get("/drafts")
def get_drafts(organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            "SELECT * FROM draft_replies WHERE organization_id = %s AND status IN ('Pending', 'send_failed', 'send_unknown', 'send_blocked', 'send_queued') ORDER BY created_at DESC",
            (organization_id,)
        )
        rows = cursor.fetchall()
        for r in rows:
            if r.get("content"):
                try:
                    r["content"] = decrypt_content(r["content"])
                except Exception:
                    pass
            if r.get("reasoning"):
                try:
                    r["reasoning"] = decrypt_content(r["reasoning"])
                except Exception:
                    pass
        return {"drafts": rows}
    except Exception as e:
        print(f"Draft fetch error: {e}")
        return {"drafts": []}
    finally:
        if 'conn' in locals(): conn.close()

@app.post("/drafts")
def create_draft(draft: DraftCreate, organization_id: str = Depends(get_organization_id)):
    conn = None
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        content_text = (draft.content or "").strip() or f"Hi,\n\nThank you for your email regarding \"{draft.subject}\". I am reviewing this and will follow up shortly.\n\nBest regards"
        enc_content = encrypt_content(content_text)
        enc_reasoning = encrypt_content(draft.reasoning or "")
        cursor.execute("""
            INSERT INTO draft_replies (email_action_id, content, recipient, subject, type, tags, reasoning, suggested_slots, organization_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
        """, (draft.email_action_id, enc_content, draft.recipient, draft.subject, draft.type, draft.tags, enc_reasoning, json.dumps(draft.suggested_slots), organization_id))
        new_id = cursor.fetchone()[0]
        conn.commit()
        return {"status": "success", "id": new_id}
    except Exception as e:
        print(f"Draft create error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create draft: {e}")
    finally:
        if conn:
            conn.close()

@app.put("/drafts/{draft_id}")
def update_draft(draft_id: int, draft: DraftUpdate, organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        enc_content = encrypt_content(draft.content)
        cursor.execute("UPDATE draft_replies SET content = %s WHERE id = %s AND organization_id = %s", (enc_content, draft_id, organization_id))
        conn.commit()
        audit(
            actor_type="user",
            action="draft.edited",
            organization_id=organization_id,
            target_type="draft",
            target_id=str(draft_id),
            outcome="success",
            metadata={"draft_id": str(draft_id), "char_diff": len(draft.content)}
        )
        return {"status": "success"}
    except Exception as e:
        print(f"Draft update error: {e}")
        return {"status": "error", "message": str(e)}
    finally:
        if 'conn' in locals(): conn.close()

@app.delete("/drafts/{draft_id}")
def delete_draft(draft_id: int, organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM draft_replies WHERE id = %s AND organization_id = %s", (draft_id, organization_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Draft not found")
        conn.commit()
        audit(
            actor_type="user",
            action="draft.rejected",
            organization_id=organization_id,
            target_type="draft",
            target_id=str(draft_id),
            outcome="success",
            metadata={"draft_id": str(draft_id), "reason": "deleted_by_user"}
        )
        return {"status": "success"}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Draft delete error: {e}")
        return {"status": "error", "message": str(e)}
    finally:
        if 'conn' in locals(): conn.close()


@app.post("/execute-draft/{draft_id}")
async def execute_draft_v2(draft_id: int, current_user: Dict[str, Any] = Depends(get_current_user)):
    """
    Execute an approved draft reply via the Dispatcher and thin proxy executor (Spec 02 §11.7).
    Guarantees: Draft is ONLY marked 'Executed' when action succeeds.
    Other states map to send_failed, send_unknown, send_blocked.
    """
    user_id = str(current_user.get("user_id") or current_user.get("id"))
    organization_id = str(current_user.get("organization_id"))

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM draft_replies WHERE id = %s AND organization_id = %s", (draft_id, organization_id))
        draft = cur.fetchone()
        if not draft:
            raise HTTPException(status_code=404, detail="Draft not found")

        # Resolve acting user's Google connection for From email
        from app.connections.resolver import resolve_connection
        conn_dict = resolve_connection(organization_id, user_id, "gmail", db_conn=conn)
        if not conn_dict:
            cur.execute("UPDATE draft_replies SET status = 'send_blocked' WHERE id = %s", (draft_id,))
            conn.commit()
            return {"status": "blocked", "error": "No active Gmail connection for user"}

        from_email = conn_dict.get("external_account_label", "")
        to_email = draft.get("recipient", "")
        subject = draft.get("subject", "Reply")
        body = draft.get("content", "")

        from app.dispatch.builders import build_gmail_send_email
        from app.dispatch.dispatcher import dispatch_action

        instr = build_gmail_send_email(
            request_id=str(draft_id),
            from_email=from_email,
            to_email=to_email,
            subject=subject,
            body=body
        )

        idem_key = f"draft_{draft_id}:send_email:1"

        # Spec 03 §9: Async queue execution (202 Accepted + queued)
        queue_active = (os.getenv("QUEUE_ENABLED") or "true").lower() in ("true", "1", "yes") and (os.getenv("PIPELINE_EXECUTION_MODE") or "queue").lower() != "inline"
        if queue_active:
            cur.execute("""
                INSERT INTO action_requests (
                    organization_id, user_id, connection_id, capability, action,
                    request_type, idempotency_key, source_email_action_id,
                    status, queued_at, created_at
                ) VALUES (
                    %s, %s, %s, 'gmail', 'send_email',
                    'EXECUTE', %s, %s,
                    'pending', now(), now()
                )
                ON CONFLICT (organization_id, idempotency_key) WHERE request_type = 'EXECUTE'
                DO UPDATE SET queued_at = now(), status = 'pending'
                RETURNING id
            """, (
                organization_id, user_id, conn_dict.get("id"),
                idem_key, draft.get("email_action_id")
            ))
            act_row = cur.fetchone()
            act_id = str(act_row["id"])

            cur.execute("UPDATE draft_replies SET status = 'send_queued' WHERE id = %s", (draft_id,))
            conn.commit()

            from app.queue.tasks.actions import dispatch_action as queue_dispatch_action
            queue_dispatch_action.delay(act_id)

            return JSONResponse(
                status_code=202,
                content={"action_id": act_id, "status": "queued"}
            )

        result = await dispatch_action(
            organization_id=organization_id,
            acting_user_id=user_id,
            capability="gmail",
            action="send_email",
            request_type="EXECUTE",
            idempotency_key=idem_key,
            http_instruction=instr,
            source_email_action_id=draft.get("email_action_id")
        )

        res_status = result.get("status")
        if res_status == "succeeded":
            cur.execute("UPDATE draft_replies SET status = 'Executed' WHERE id = %s", (draft_id,))
            audit(
                actor_type="user",
                action="draft.approved",
                organization_id=organization_id,
                target_type="draft",
                target_id=str(draft_id),
                outcome="success",
                metadata={"draft_id": str(draft_id), "email_action_id": str(draft.get("email_action_id") or "")}
            )
        elif res_status == "outcome_unknown":
            cur.execute("UPDATE draft_replies SET status = 'send_unknown' WHERE id = %s", (draft_id,))
        elif res_status == "blocked":
            cur.execute("UPDATE draft_replies SET status = 'send_blocked' WHERE id = %s", (draft_id,))
        else:
            cur.execute("UPDATE draft_replies SET status = 'send_failed' WHERE id = %s", (draft_id,))

        conn.commit()
        return result
    finally:
        conn.close()

@app.get("/scheduled-emails")
def get_scheduled_emails(organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT id, payload->>'sender_email' as sender, payload->>'subject' as subject, 
            scheduling_status, scheduled_time, google_event_id 
            FROM email_actions 
            WHERE scheduling_status = 'Confirmed' AND organization_id = %s
            ORDER BY COALESCE(scheduled_time, '2099-01-01'::timestamp) ASC
        """, (organization_id,))
        return {"scheduled": cursor.fetchall()}
    except Exception as e:
        print(f"Scheduled fetch error details: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"scheduled": []}
    finally:
        if 'conn' in locals(): conn.close()

@app.put("/email-actions/{id}/scheduling")
def update_email_scheduling(id: int, update: SchedulingUpdate, organization_id: str = Depends(get_organization_id)):
    try:
        # Redis Lock implementation (5 minutes)
        if redis_client:
            lock_key = f"lock:mail:{id}"
            if redis_client.exists(lock_key):
                return {"status": "error", "message": "Mail is currently locked for processing. Please wait 5 minutes."}
            redis_client.setex(lock_key, 300, "locked")
        
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE email_actions 
            SET scheduling_status = %s, scheduled_time = %s 
            WHERE id = %s AND organization_id = %s
        """, (update.status, update.scheduled_time, id, organization_id))
        conn.commit()
        return {"status": "success"}
    except Exception as e:
        print(f"Scheduling update error: {e}")
        return {"status": "error", "message": str(e)}
    finally:
        if 'conn' in locals(): conn.close()

class ConfirmUpdate(BaseModel):
    google_event_id: str
    scheduled_time: str | None = None

class TimeUpdate(BaseModel):
    scheduled_time: str

@app.patch("/email-actions/{id}/set-time")
def set_email_time(id: int, update: TimeUpdate, organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        cursor.execute("UPDATE email_actions SET scheduled_time = %s WHERE id = %s AND organization_id = %s", (update.scheduled_time, id, organization_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Email action not found")
        conn.commit()
        return {"status": "success"}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Set time error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if 'conn' in locals(): conn.close()

@app.patch("/email-actions/{id}/confirm")
def confirm_email_meeting(id: int, update: ConfirmUpdate, organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE email_actions 
            SET scheduling_status = 'Confirmed', 
                google_event_id = %s,
                scheduled_time = COALESCE(%s, scheduled_time)
            WHERE id = %s AND organization_id = %s
        """, (update.google_event_id, update.scheduled_time, id, organization_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Email action not found")
        conn.commit()
        return {"status": "success"}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Confirmation update error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if 'conn' in locals(): conn.close()

@app.put("/email-actions/{id}/ignore")
def ignore_email_action(id: int, organization_id: str = Depends(get_organization_id)):
    try:
        conn = get_db_connection(org_id=organization_id)
        cursor = conn.cursor()
        cursor.execute("UPDATE email_actions SET scheduling_status = 'Ignored' WHERE id = %s AND organization_id = %s", (id, organization_id))
        conn.commit()
        return {"status": "success"}
    except Exception as e:
        print(f"Ignore update error: {e}")
        return {"status": "error", "message": str(e)}
    finally:
        if 'conn' in locals(): conn.close()


# ── AI ASSISTANT CONFIG ───────────────────────────────────
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

class UserProfile(BaseModel):
    name: str
    tone_preference: str
    signature: str
    daily_goal: str

@app.get("/user-profile")
async def get_user_profile(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Fetches the persistent user profile from the database for the authenticated user."""
    try:
        conn = get_db_connection(org_id=str(current_user['organization_id']))
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            "SELECT name, tone_preference, signature, daily_goal FROM user_profiles WHERE user_id = %s",
            (current_user["user_id"],)
        )
        row = cursor.fetchone()
        return row if row else {"name": current_user.get("email", "User"), "tone_preference": "Professional", "signature": "", "daily_goal": ""}
    except Exception as e:
        print(f"Profile fetch error: {e}")
        return {"name": current_user.get("email", "User"), "tone_preference": "Professional", "signature": "", "daily_goal": ""}
    finally:
        if 'conn' in locals(): conn.close()

@app.post("/user-profile")
async def update_user_profile(profile: UserProfile, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Updates the persistent user profile in the database for the authenticated user."""
    try:
        conn = get_db_connection(org_id=str(current_user['organization_id']))
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE user_profiles 
            SET name = %s, tone_preference = %s, signature = %s, daily_goal = %s, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = %s
        """, (profile.name, profile.tone_preference, profile.signature, profile.daily_goal, current_user["user_id"]))
        conn.commit()
        return {"status": "success"}
    except Exception as e:
        print(f"Profile update error: {e}")
        return {"status": "error", "message": str(e)}
    finally:
        if 'conn' in locals(): conn.close()

class ChatRequest(BaseModel):
    message: str
    page_context: str
    history: List[Dict[str, str]]

@app.post("/chat-assistant")
async def chat_assistant(req: ChatRequest, current_user: dict = Depends(get_current_user)):
    """
    AI Assistant Endpoint: Processes user queries using Llama 3.3 70B
    with knowledge of the LIVE user profile and recent email history.
    """
    groq_api_key = os.getenv("GROQ_API_KEY", "")
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.7, groq_api_key=groq_api_key)
    
    # 1. Fetch live user profile using authenticated user's organization
    profile = await get_user_profile(current_user["user_id"], current_user["organization_id"])
    
    # 2. Fetch some email context (explicitly include effective timestamps so the model can determine newest-first)
    email_context = ""
    try:
        conn = get_db_connection(org_id=str(current_user['organization_id']))
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        # Only fetch emails for this user's organization
        cursor.execute(
            "SELECT id, payload, created_at, email_received_at FROM email_actions WHERE organization_id = %s ORDER BY COALESCE(email_received_at, created_at) DESC LIMIT 10",
            (current_user["organization_id"],)
        )
        rows = cursor.fetchall()
        
        enriched = []
        for r in rows:
            payload = r['payload']
            # payload may be stored as JSONB (dict) or text
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except Exception:
                    pass
            
            effective_ts = r['email_received_at'] if r.get('email_received_at') else r.get('created_at')
            enriched.append({
                "id": r['id'],
                "effective_received_at": (effective_ts.isoformat() if effective_ts else None),
                "created_at": (r['created_at'].isoformat() if r.get('created_at') else None),
                "payload": payload
            })
        
        # Make it explicit to the LLM that the list is ordered newest-first
        email_context = "NOTE: The following list is ordered newest-first (index 0 is the most recent).\n" + json.dumps(enriched, indent=2)
    except Exception as e:
        print(f"Chat context fetch error: {e}")
    finally:
        if 'conn' in locals(): conn.close()

    # 2. Build Prompt (Chain-of-Thought + Agentic Logic)
    system_prompt = f"""You are the SoMailer AI Assistant. You follow a strict 'Logic First' reasoning pattern.
User Profile: {json.dumps(profile)}
Current Page: {req.page_context}

Available Context (Last 10 processed emails):
{email_context}

Reasoning Framework (Always follow this before responding):
1. **Analyze Intent**: Determine exactly what the user is asking.
2. **Context Retrieval**: Look at the current page and provided email history to find relevant facts.
3. **Drafting Strategy**: 
   - If the request is about **Scheduling**: 
     - Check preferred tone ({profile.get('tone_preference')}).
     - Identify time-slots in the relevant email.
     - Propose a draft that asks for confirmation or suggests a clear window.
   - If the request is a **Summary**: Identify actionable intelligence (dates, figures).
4. **Injection**: Ensure the response ends with the user's signature if it's a draft.

Guidelines:
- Maintain the '{profile.get('tone_preference')}' voice of {profile.get('name')}.
- Use the signature: \"{profile.get('signature')}\" for all drafted replies.
- Be proactive. If an email is urgent, suggest the next concrete step."""

    # 3. Convert history to LangChain format (with truncation check handled in frontend, but safe to verify roles)
    messages = [SystemMessage(content=system_prompt)]
    for h in req.history:
        if h['role'] == 'user':
            messages.append(HumanMessage(content=h['text']))
        else:
            messages.append(AIMessage(content=h['text']))
    
    messages.append(HumanMessage(content=req.message))

    try:
        response = llm.invoke(messages)
        content = response.content
        if isinstance(content, list):
            text_parts = [part.get("text", "") if isinstance(part, dict) else str(part) for part in content]
            text = "".join(text_parts).strip()
        else:
            text = str(content).strip()
        return {"text": text}
    except Exception as e:
        return {"text": f"I'm sorry, I encountered an error: {str(e)}"}
