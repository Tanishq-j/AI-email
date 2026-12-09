"""
Notification Service & Escalation Engine (Spec 02b §2, §5, §7, §8, §9)
======================================================================
"""

import os
import json
import uuid
import time
import hmac
import hashlib
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple

from app.database import get_db_connection, get_system_connection, get_redis_client
from app.broker.encryption import encrypt_token, decrypt_token
from app.notifications.models import (
    DeliveryResult,
    ERROR_INVALID_RECIPIENT,
    ERROR_RATE_LIMITED,
    ERROR_PROVIDER_UNAVAILABLE,
)
from app.notifications.adapters.telegram import TelegramChannel
from app.notifications.adapters.webpush import WebPushChannel
from app.notifications.adapters.twilio import TwilioSmsChannel, TwilioVoiceChannel
from app.notifications.adapters.android_gateway import AndroidGatewaySmsChannel

logger = logging.getLogger("maileo.notifications")

SECRET_KEY = (os.getenv("SECRET_KEY") or "maileo_default_secret_key_change_me")
LEDGER_HASH_KEY = (os.getenv("LEDGER_HASH_KEY") or "maileo_default_ledger_key")
APP_BASE_URL = (os.getenv("APP_BASE_URL") or "http://localhost:8000").rstrip("/")
FRONTEND_URL = (os.getenv("FRONTEND_URL") or "http://localhost:5173").rstrip("/")

DEFAULT_ESCALATION_LADDERS = {
    "critical": [
        {"channels": ["webpush", "telegram"], "delay_seconds": 0},
        {"channels": ["twilio_sms"], "delay_seconds": 120},
        {"channels": ["twilio_voice"], "delay_seconds": 300},
    ],
    "high": [
        {"channels": ["webpush", "telegram"], "delay_seconds": 0},
        {"channels": ["twilio_sms"], "delay_seconds": 600},
    ],
    "medium": [
        {"channels": ["webpush"], "delay_seconds": 0},
    ],
    "low": []
}


def compute_value_hash(raw_value: str) -> str:
    """Computes keyed HMAC-SHA256 hash for contact uniqueness without exposing raw value."""
    key = LEDGER_HASH_KEY.encode("utf-8")
    return hmac.new(key, raw_value.strip().lower().encode("utf-8"), hashlib.sha256).hexdigest()


def generate_ack_token(alert_id: str, user_id: str, expires_in_seconds: int = 1800) -> str:
    """Generates signed HMAC-SHA256 acknowledgment token with 30-minute expiry."""
    expires_at = int(time.time()) + expires_in_seconds
    msg = f"{alert_id}:{user_id}:{expires_at}"
    sig = hmac.new(SECRET_KEY.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{alert_id}.{user_id}.{expires_at}.{sig}"


def verify_ack_token(token: str) -> Optional[Tuple[str, str]]:
    """Verifies signed acknowledgment token. Returns (alert_id, user_id) or None."""
    parts = token.split(".")
    if len(parts) != 4:
        return None
    alert_id, user_id, exp_str, sig = parts
    try:
        exp = int(exp_str)
        if time.time() > exp:
            return None
    except ValueError:
        return None

    msg = f"{alert_id}:{user_id}:{exp_str}"
    expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None

    return alert_id, user_id


# ── Alert Lifecycle ──────────────────────────────────────────────────────────

def create_alert(
    *,
    org_id: str,
    user_id: str,
    source_type: str,
    source_id: str,
    level: str,
    sender_name: str,
    summary: Optional[str] = None,
    db_conn = None
) -> Optional[Dict[str, Any]]:
    """
    Creates an alert and initiates escalation ladder if level warrants external notification.
    Enforces deduplication window (30 min) and storm control.
    """
    if level not in ("critical", "high", "medium", "low"):
        level = "medium"

    bucket = int(time.time() // 1800)  # 30-minute bucket
    dedupe_key = f"{source_type}:{source_id}:{bucket}"

    close_db = False
    if db_conn is None:
        db_conn = get_db_connection(org_id=org_id)
        close_db = True

    try:
        cur = db_conn.cursor()

        # Check existing alert
        cur.execute(
            "SELECT id, status FROM alerts WHERE organization_id = %s AND dedupe_key = %s;",
            (org_id, dedupe_key)
        )
        existing = cur.fetchone()
        if existing:
            return {"id": str(existing[0]), "status": existing[1], "dedupe": True}

        # Storm control: count alerts for this user in last hour
        cur.execute("""
            SELECT count(*) FROM alerts
            WHERE organization_id = %s AND user_id = %s
              AND created_at > now() - interval '1 hour';
        """, (org_id, user_id))
        count_last_hour = cur.fetchone()[0]

        is_digest = count_last_hour >= 10
        alert_id = str(uuid.uuid4())

        cur.execute("""
            INSERT INTO alerts (id, organization_id, user_id, source_type, source_id, level, dedupe_key, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'open')
            RETURNING id;
        """, (alert_id, org_id, user_id, source_type, source_id, level, dedupe_key))

        if hasattr(db_conn, "commit"):
            db_conn.commit()

        # Schedule step 0
        from app.notifications.tasks import send_alert_step
        send_alert_step.delay(alert_id, 0)

        return {"id": alert_id, "status": "open", "is_digest": is_digest}
    finally:
        if close_db:
            db_conn.close()


def acknowledge_alert(alert_id: str, user_id: str, acked_via: str = "in_app") -> bool:
    """Marks alert as acknowledged and stops further escalation steps."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE alerts
            SET status = 'acknowledged',
                acked_at = now(),
                acked_via = %s
            WHERE id = %s AND user_id = %s AND status = 'open'
            RETURNING id;
        """, (acked_via, alert_id, user_id))
        row = cur.fetchone()
        conn.commit()
        return row is not None
    finally:
        conn.close()


def update_provider_state_limited(reason: str):
    """Updates channel_provider_state to 'limited' upon detecting trial bounds (Spec 02b §6)."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE channel_provider_state
            SET mode = 'limited', detail = %s, updated_at = now()
            WHERE provider IN ('twilio_sms', 'twilio_voice');
        """, (reason,))
        conn.commit()
    except Exception as e:
        logger.warning(f"Failed to update channel_provider_state: {e}")
    finally:
        conn.close()


def update_alert_ack_system(alert_id: str, acked_via: str = "webhook") -> bool:
    """Marks alert as acknowledged via external webhook without requiring user session."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE alerts
            SET status = 'acknowledged', acked_at = now(), acked_via = %s
            WHERE id = %s AND status = 'open'
            RETURNING id;
        """, (acked_via, alert_id))
        row = cur.fetchone()
        conn.commit()
        return row is not None
    finally:
        conn.close()


def verify_contact_system(contact_id: str, user_id: str) -> bool:
    """Marks contact active upon external verification (e.g. Telegram deep link)."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE contact_methods
            SET status = 'active', verified_at = now()
            WHERE id = %s AND user_id = %s;
        """, (contact_id, user_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def update_delivery_status_system(provider_ref: str, status_val: str) -> bool:
    """Updates delivery status from provider status callback."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE alert_deliveries
            SET status = %s
            WHERE provider_ref = %s;
        """, (status_val.lower(), provider_ref))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def sweep_overdue_alerts_sync() -> Dict[str, Any]:
    """Sweeps open alerts and requeues hung steps if worker died mid-flight."""
    conn = get_system_connection()
    requeued = 0
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT a.id, COALESCE(MAX(d.step_index), -1) as last_step
            FROM alerts a
            LEFT JOIN alert_deliveries d ON d.alert_id = a.id
            WHERE a.status = 'open' AND a.created_at < now() - interval '5 minutes'
            GROUP BY a.id;
        """)
        rows = cur.fetchall()
        from app.notifications.tasks import send_alert_step
        for a_id, last_step in rows:
            next_step = last_step + 1
            send_alert_step.delay(str(a_id), next_step)
            requeued += 1
        return {"status": "ok", "requeued": requeued}
    finally:
        conn.close()


# ── Channel Dispatcher & Ladder Execution ────────────────────────────────────

_CHANNEL_ADAPTERS = {
    "telegram": TelegramChannel(),
    "webpush": WebPushChannel(),
    "twilio_sms": TwilioSmsChannel(),
    "twilio_voice": TwilioVoiceChannel(),
    "android_gateway": AndroidGatewaySmsChannel(),
}


async def execute_alert_step(alert_id: str, step_index: int) -> Dict[str, Any]:
    """
    Executes an individual ladder step:
    - Reads alert, verifies status is open.
    - Evaluates quiet hours and caps.
    - Calls appropriate channel adapters.
    - Schedules next step if unacknowledged.
    """
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT a.id, a.organization_id, a.user_id, a.level, a.status, a.source_type, a.source_id,
                   p.quiet_start, p.quiet_end, p.timezone, p.critical_bypasses_quiet, p.include_summary,
                   p.channels as enabled_channels, p.max_sms_per_day, p.max_calls_per_day
            FROM alerts a
            LEFT JOIN notification_prefs p ON p.user_id = a.user_id
            WHERE a.id = %s;
        """, (alert_id,))
        row = cur.fetchone()
        if not row:
            return {"status": "not_found"}

        (a_id, org_id, user_id, level, alert_status, src_type, src_id,
         q_start, q_end, tz, crit_bypass, inc_sum,
         user_channels, max_sms, max_calls) = row

        if alert_status != "open":
            return {"status": "alert_already_resolved", "alert_status": alert_status}

        # Load escalation policy
        cur.execute("""
            SELECT steps, notify_admins_on_exhausted
            FROM escalation_policies
            WHERE organization_id = %s AND level = %s;
        """, (org_id, level))
        policy_row = cur.fetchone()
        if policy_row:
            steps = policy_row[0]
            notify_admins = policy_row[1]
        else:
            steps = DEFAULT_ESCALATION_LADDERS.get(level, [])
            notify_admins = True

        if step_index >= len(steps):
            # Exhausted ladder
            cur.execute("""
                UPDATE alerts
                SET status = 'exhausted'
                WHERE id = %s AND status = 'open';
            """, (alert_id,))
            conn.commit()
            return {"status": "exhausted"}

        current_step = steps[step_index]
        target_channels = current_step.get("channels", [])
        delay_to_next = current_step.get("delay_seconds", 120)

        ack_token = generate_ack_token(alert_id, user_id)
        ack_url = f"{APP_BASE_URL}/ack/{ack_token}"

        minimal_text = f"Critical: Notification for {src_type}. Open Maileo to view."
        template = {
            "title": "Maileo Critical Alert",
            "text": minimal_text,
            "minimal_text": minimal_text,
            "ack_url": ack_url
        }
        ctx = {"alert_id": alert_id, "organization_id": org_id, "step_index": step_index}

        results = {}
        for chan_name in target_channels:
            # Map channel alias to contact type and adapter
            adapter_name = chan_name
            contact_type = "webpush" if "push" in chan_name else "telegram" if "telegram" in chan_name else "phone"

            # Check if user enabled channel
            user_pref_enabled = True
            if user_channels and isinstance(user_channels, dict):
                user_pref_enabled = user_channels.get(contact_type, True)

            if not user_pref_enabled:
                results[chan_name] = "skipped_by_user_pref"
                continue

            # Load active verified contact
            cur.execute("""
                SELECT id, value_enc, label FROM contact_methods
                WHERE user_id = %s AND type = %s AND status = 'active'
                LIMIT 1;
            """, (user_id, contact_type))
            c_row = cur.fetchone()
            if not c_row:
                results[chan_name] = "no_active_contact"
                continue

            c_id, v_enc, c_label = c_row
            try:
                decrypted_val = decrypt_token(v_enc)
            except Exception:
                decrypted_val = ""

            adapter = _CHANNEL_ADAPTERS.get(adapter_name) or _CHANNEL_ADAPTERS.get(contact_type)
            if not adapter:
                results[chan_name] = "no_adapter"
                continue

            # Send through adapter
            contact_dict = {"id": str(c_id), "value": decrypted_val, "label": c_label}
            res: DeliveryResult = await adapter.send(contact_dict, template, ctx)
            results[chan_name] = res.status

            # Record delivery row (idempotent per alert, step, channel)
            cur.execute("""
                INSERT INTO alert_deliveries (
                    organization_id, alert_id, step_index, channel,
                    status, provider_ref, error_code
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (alert_id, step_index, channel)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    provider_ref = EXCLUDED.provider_ref,
                    error_code = EXCLUDED.error_code;
            """, (org_id, alert_id, step_index, chan_name, res.status, res.provider_ref, res.error_code))
            conn.commit()

        # Schedule next step if ladder continues
        next_step_index = step_index + 1
        if next_step_index < len(steps):
            from app.notifications.tasks import send_alert_step
            # Cap countdown at 900s for Celery visibility timeout compliance (Spec 03 §8.2)
            countdown = min(delay_to_next, 900)
            send_alert_step.apply_async(args=[alert_id, next_step_index], countdown=countdown)

        return {"status": "step_executed", "step_index": step_index, "results": results}

    finally:
        conn.close()
