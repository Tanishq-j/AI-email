"""
Notifications & Alerting Router (Spec 02b §8)
==============================================

Provides endpoints for:
- Contact management (add, verify, delete, test)
- Notification preferences (quiet hours, channels, summary opt-in)
- Escalation policy configuration (per level)
- Recent alerts & acknowledgments
- Telegram & Twilio webhooks
"""

import os
import json
import uuid
import hmac
import secrets
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from uuid import UUID
from pydantic import BaseModel, Field
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, Depends, HTTPException, Header, Request, status, Response
from fastapi.responses import HTMLResponse, JSONResponse

from app.auth import get_current_user
from app.database import get_db_connection, get_redis_client
from app.broker.encryption import encrypt_token, decrypt_token
from app.notifications.service import (
    compute_value_hash,
    create_alert,
    acknowledge_alert,
    verify_ack_token,
    verify_contact_system,
    update_alert_ack_system,
    update_delivery_status_system,
    DEFAULT_ESCALATION_LADDERS,
)

logger = logging.getLogger("maileo.notifications.router")

FRONTEND_URL = (os.getenv("FRONTEND_URL") or "http://localhost:5173").rstrip("/")

router = APIRouter(prefix="/api/v1", tags=["notifications"])

TELEGRAM_PATH_SECRET = (os.getenv("TELEGRAM_PATH_SECRET") or "maileo_default_tg_secret")
TELEGRAM_BOT_USERNAME = (os.getenv("TELEGRAM_BOT_USERNAME") or "MaileoAlertsBot")


# ── Pydantic Request Models ──────────────────────────────────────────────────

class AddContactRequest(BaseModel):
    type: str  # 'phone', 'telegram', 'webpush'
    value: str  # Phone number, or push subscription JSON
    label: Optional[str] = None


class VerifyContactRequest(BaseModel):
    code: str


class UpdatePreferencesRequest(BaseModel):
    timezone: Optional[str] = "UTC"
    quiet_start: Optional[str] = None
    quiet_end: Optional[str] = None
    critical_bypasses_quiet: Optional[bool] = True
    include_summary: Optional[bool] = False
    channels: Optional[Dict[str, bool]] = Field(default_factory=dict)
    max_sms_per_day: Optional[int] = 5
    max_calls_per_day: Optional[int] = 2


class UpdateEscalationPolicyRequest(BaseModel):
    steps: List[Dict[str, Any]]
    notify_admins_on_exhausted: bool = True


class TestAlertRequest(BaseModel):
    level: str = "critical"


# ── 1. Contact Methods Management ────────────────────────────────────────────

@router.get("/notifications/contacts")
def list_contacts(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id, type, value_enc, label, verified_at, status, status_detail, created_at
            FROM contact_methods
            WHERE user_id = %s
            ORDER BY created_at DESC;
        """, (user_id,))
        rows = cur.fetchall()

        contacts = []
        for r in rows:
            # Mask sensitive values in UI list
            val = ""
            try:
                decrypted = decrypt_token(r["value_enc"])
                if not decrypted:
                    val = "[Encrypted]"
                elif r["type"] == "phone":
                    val = decrypted[:3] + "****" + decrypted[-3:] if len(decrypted) >= 6 else "***"
                elif r["type"] == "telegram":
                    val = f"Chat ID: {decrypted[:3]}***"
                else:
                    val = "Web Push Subscription"
            except Exception:
                val = "[Encrypted]"

            contacts.append({
                "id": str(r["id"]),
                "type": r["type"],
                "masked_value": val,
                "label": r["label"],
                "verified_at": r["verified_at"].isoformat() if r["verified_at"] else None,
                "status": r["status"],
                "status_detail": r["status_detail"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            })
        return {"contacts": contacts}
    finally:
        conn.close()


@router.post("/notifications/contacts")
async def add_contact(req: AddContactRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    if req.type not in ("phone", "telegram", "webpush"):
        raise HTTPException(status_code=400, detail="Invalid contact type. Must be phone, telegram, or webpush")

    v_hash = compute_value_hash(req.value)
    v_enc = encrypt_token(req.value.strip())

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor()

        # Enforce max 2 phone numbers per user (Spec 02b §7)
        if req.type == "phone":
            cur.execute("SELECT count(*) FROM contact_methods WHERE user_id = %s AND type = 'phone';", (user_id,))
            if cur.fetchone()[0] >= 2:
                raise HTTPException(status_code=400, detail="Maximum of 2 phone numbers permitted per user.")

        c_id = str(uuid.uuid4())
        initial_status = "active" if req.type == "webpush" else "pending"
        verified_at = "now()" if req.type == "webpush" else "NULL"

        cur.execute(f"""
            INSERT INTO contact_methods (
                id, organization_id, user_id, type, value_enc, value_hash, label, status, verified_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, {verified_at})
            ON CONFLICT (user_id, type, value_hash)
            DO UPDATE SET status = EXCLUDED.status, label = EXCLUDED.label
            RETURNING id;
        """, (c_id, org_id, user_id, req.type, v_enc, v_hash, req.label, initial_status))
        conn.commit()

        # Handle verification initiation
        extra: Dict[str, Any] = {}
        if req.type == "phone":
            code = f"{secrets.randbelow(900000) + 100000}"
            r = get_redis_client()
            if r:
                r.set(f"verify:phone:{user_id}:{c_id}", code, ex=600)  # 10 min TTL
            extra["verification_required"] = True
            extra["message"] = "Verification code generated (valid 10 minutes)."
            if (os.getenv("APP_ENV") or "").strip().lower() != "production":
                extra["code_preview"] = code  # Exposed in dev/test only

        elif req.type == "telegram":
            link_token = secrets.token_urlsafe(16)
            r = get_redis_client()
            if r:
                r.set(f"verify:tg:{link_token}", f"{user_id}:{c_id}", ex=900)  # 15 min TTL
            extra["telegram_link"] = f"https://t.me/{TELEGRAM_BOT_USERNAME}?start={link_token}"
            extra["verification_required"] = True

        return {"contact_id": c_id, "status": initial_status, **extra}
    finally:
        conn.close()


@router.post("/notifications/contacts/{contact_id}/verify")
def verify_contact(contact_id: str, req: VerifyContactRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    r = get_redis_client()
    expected_code = r.get(f"verify:phone:{user_id}:{contact_id}") if r else None
    if not expected_code or expected_code != req.code.strip():
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE contact_methods
            SET status = 'active', verified_at = now()
            WHERE id = %s AND user_id = %s;
        """, (contact_id, user_id))
        conn.commit()
        if r:
            r.delete(f"verify:phone:{user_id}:{contact_id}")
        return {"verified": True, "contact_id": contact_id}
    finally:
        conn.close()


@router.delete("/notifications/contacts/{contact_id}")
def delete_contact(contact_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM contact_methods WHERE id = %s AND user_id = %s;", (contact_id, user_id))
        conn.commit()
        return {"deleted": True, "contact_id": contact_id}
    finally:
        conn.close()


# ── 2. Preferences & Escalation Policies ─────────────────────────────────────

@router.get("/notifications/preferences")
def get_preferences(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM notification_prefs WHERE user_id = %s;", (user_id,))
        row = cur.fetchone()
        if not row:
            return {
                "timezone": "UTC",
                "quiet_start": None,
                "quiet_end": None,
                "critical_bypasses_quiet": True,
                "include_summary": False,
                "channels": {"webpush": True, "telegram": True, "sms": False, "voice": False},
                "max_sms_per_day": 5,
                "max_calls_per_day": 2,
            }
        return dict(row)
    finally:
        conn.close()


@router.put("/notifications/preferences")
def update_preferences(req: UpdatePreferencesRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO notification_prefs (
                user_id, organization_id, timezone, quiet_start, quiet_end,
                critical_bypasses_quiet, include_summary, channels,
                max_sms_per_day, max_calls_per_day
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id)
            DO UPDATE SET
                timezone = EXCLUDED.timezone,
                quiet_start = EXCLUDED.quiet_start,
                quiet_end = EXCLUDED.quiet_end,
                critical_bypasses_quiet = EXCLUDED.critical_bypasses_quiet,
                include_summary = EXCLUDED.include_summary,
                channels = EXCLUDED.channels,
                max_sms_per_day = EXCLUDED.max_sms_per_day,
                max_calls_per_day = EXCLUDED.max_calls_per_day;
        """, (
            user_id, org_id, req.timezone, req.quiet_start, req.quiet_end,
            req.critical_bypasses_quiet, req.include_summary,
            json.dumps(req.channels), req.max_sms_per_day, req.max_calls_per_day
        ))
        conn.commit()
        return {"updated": True}
    finally:
        conn.close()


@router.get("/notifications/escalation-policies")
def list_escalation_policies(current_user: Dict[str, Any] = Depends(get_current_user)):
    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT level, steps, notify_admins_on_exhausted FROM escalation_policies WHERE organization_id = %s;", (org_id,))
        rows = {r["level"]: dict(r) for r in cur.fetchall()}

        # Merge with defaults
        out = {}
        for lvl, default_steps in DEFAULT_ESCALATION_LADDERS.items():
            if lvl in rows:
                out[lvl] = rows[lvl]
            else:
                out[lvl] = {
                    "level": lvl,
                    "steps": default_steps,
                    "notify_admins_on_exhausted": True
                }
        return {"policies": out}
    finally:
        conn.close()


@router.put("/notifications/escalation-policies/{level}")
def update_escalation_policy(
    level: str,
    req: UpdateEscalationPolicyRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    role = current_user.get("role", "member")
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners or admins may modify escalation policies.")

    if level not in ("critical", "high", "medium", "low"):
        raise HTTPException(status_code=400, detail="Invalid alert level")

    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO escalation_policies (organization_id, level, steps, notify_admins_on_exhausted)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (organization_id, level)
            DO UPDATE SET steps = EXCLUDED.steps, notify_admins_on_exhausted = EXCLUDED.notify_admins_on_exhausted;
        """, (org_id, level, json.dumps(req.steps), req.notify_admins_on_exhausted))
        conn.commit()
        return {"updated": True, "level": level}
    finally:
        conn.close()


# ── 3. Alerts & Acknowledgment ───────────────────────────────────────────────

@router.get("/notifications/alerts")
def list_alerts(limit: int = 20, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT a.id, a.level, a.status, a.source_type, a.source_id,
                   a.created_at, a.acked_at, a.acked_via,
                   COUNT(d.id) as delivery_attempts
            FROM alerts a
            LEFT JOIN alert_deliveries d ON d.alert_id = a.id
            WHERE a.organization_id = %s AND a.user_id = %s
            GROUP BY a.id
            ORDER BY a.created_at DESC
            LIMIT %s;
        """, (org_id, user_id, limit))
        rows = cur.fetchall()
        return {"alerts": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.post("/notifications/alerts/{alert_id}/acknowledge")
def acknowledge_alert_endpoint(alert_id: UUID, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    alert_id_str = str(alert_id)
    acked = acknowledge_alert(alert_id_str, user_id, acked_via="in_app")
    if not acked:
        raise HTTPException(status_code=404, detail="Alert not found or already acknowledged")
    return {"acknowledged": True, "alert_id": alert_id_str}


@router.post("/notifications/test-alert")
def send_test_alert(req: TestAlertRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["user_id"])
    org_id = str(current_user["organization_id"])

    res = create_alert(
        org_id=org_id,
        user_id=user_id,
        source_type="test",
        source_id=f"test_{secrets.token_hex(4)}",
        level=req.level,
        sender_name="Maileo Test Runner"
    )
    return {"success": True, "alert": res}


# ── 4. Webhooks & Public Ack Link ─────────────────────────────────────────────

@router.post("/webhooks/telegram/{path_secret}")
async def telegram_webhook(
    path_secret: str,
    req: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None)
):
    """Handles incoming Telegram bot callbacks and deep-link /start tokens."""
    if not TELEGRAM_PATH_SECRET:
        if (os.getenv("APP_ENV") or "").strip().lower() == "production":
            raise HTTPException(status_code=503, detail="Telegram webhook secret not configured")
    elif not hmac.compare_digest(path_secret, TELEGRAM_PATH_SECRET):
        raise HTTPException(status_code=403, detail="Forbidden")
    tg_header_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET_TOKEN", "")
    if tg_header_secret and not hmac.compare_digest(x_telegram_bot_api_secret_token or "", tg_header_secret):
        raise HTTPException(status_code=403, detail="Forbidden")

    body = await req.json()
    message = body.get("message", {})
    text = message.get("text", "")
    chat_id = str(message.get("chat", {}).get("id", ""))

    # Handle /start <token>
    if text.startswith("/start "):
        link_token = text.split(" ")[1].strip()
        r = get_redis_client()
        stored = r.get(f"verify:tg:{link_token}") if r else None
        if stored:
            user_id, contact_id = stored.split(":")
            verify_contact_system(contact_id, user_id)
            if r:
                r.delete(f"verify:tg:{link_token}")

    # Handle inline keyboard callback_query
    cb = body.get("callback_query", {})
    if cb:
        cb_data = cb.get("data", "")
        if cb_data.startswith("ack:"):
            target_alert_id = cb_data.split(":")[1]
            update_alert_ack_system(target_alert_id, acked_via="telegram")

    return {"ok": True}


@router.post("/webhooks/twilio/status")
async def twilio_status_webhook(req: Request):
    """Twilio SMS/Voice status callback webhook."""
    form = await req.form()
    message_sid = form.get("MessageSid") or form.get("CallSid")
    status_val = form.get("MessageStatus") or form.get("CallStatus")

    if message_sid and status_val:
        update_delivery_status_system(message_sid, status_val)

    return Response(content="<Response/>", media_type="application/xml")


# ── Public Signed Link GET /ack/{token} ───────────────────────────────────────

@router.get("/ack/{token}", response_class=HTMLResponse)
def acknowledge_signed_token(token: str):
    """
    Public HMAC-signed one-click acknowledgment link (Spec 02b §8).
    Minimal, distraction-free confirmation page.
    """
    verified = verify_ack_token(token)
    if not verified:
        return HTMLResponse(
            "<html><body style='font-family: sans-serif; text-align: center; padding: 40px;'>"
            "<h2>Invalid or Expired Link</h2>"
            "<p>This acknowledgment link is invalid or has expired.</p>"
            "</body></html>",
            status_code=400
        )

    alert_id, user_id = verified
    acked = acknowledge_alert(alert_id, user_id, acked_via="signed_link")

    if not acked:
        return HTMLResponse(
            "<html><body style='font-family: sans-serif; text-align: center; padding: 40px;'>"
            "<h2>Alert Already Acknowledged</h2>"
            "<p>This alert has already been acknowledged or resolved.</p>"
            f"<p><a href='{FRONTEND_URL}'>Open Maileo</a></p>"
            "</body></html>"
        )

    return HTMLResponse(
        "<html><body style='font-family: sans-serif; text-align: center; padding: 40px;'>"
        "<h2>Alert Acknowledged</h2>"
        "<p>Thank you. Your acknowledgment has been recorded and escalation stopped.</p>"
        f"<p><a href='{FRONTEND_URL}'>Open Maileo</a></p>"
        "</body></html>"
    )
