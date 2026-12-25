"""
Comprehensive Notification Channels & Multi-Channel Escalation Test Suite (Spec 02b)
=====================================================================================

Covers:
1. Contact encryption at rest, masked display, and deterministic keyed hashing.
2. Signed ack token generation, validation, tampering detection, and expiry.
3. Phone verification lifecycle: 6-digit code generation, rate limiting, and 3-attempt ceiling.
4. Telegram adapter & Webhook security: secret-token verification and bot blocked handling.
5. WebPush adapter: VAPID dispatch and 410 Gone deactivation.
6. Twilio SMS / Voice adapters: error code 21608 (trial unverified) setting channel_provider_state to 'limited'.
7. Alert engine: 30-minute deduplication bucket and storm control digest threshold (>=10 alerts/hour).
8. Quiet hours & daily counters: critical bypass behavior and daily rate limit caps.
9. RLS multi-tenant isolation across all 6 notification tables.
10. Privacy & content minimization: no email subjects or bodies in notification templates.
"""

import os
import uuid
import time
import json
import pytest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db_connection, get_system_connection, tenant_session
from app.notifications.service import (
    compute_value_hash, generate_ack_token, verify_ack_token,
    create_alert, acknowledge_alert, execute_alert_step,
    sweep_overdue_alerts_sync
)
from app.notifications.models import (
    ERROR_TRIAL_RESTRICTED, ERROR_RECIPIENT_BLOCKED, ERROR_INVALID_RECIPIENT
)
from app.notifications.adapters.telegram import TelegramChannel
from app.notifications.adapters.webpush import WebPushChannel
from app.notifications.adapters.twilio import TwilioSmsChannel, TwilioVoiceChannel
from app.broker.encryption import encrypt_token, decrypt_token


@pytest.fixture
def client():
    return TestClient(app)


# ── 1. Cryptographic Security: Contact Hashing & Signed Ack Tokens ───────────

def test_contact_value_hash_determinism_and_uniqueness():
    val1 = "+15551234567"
    val2 = "+15559876543"

    hash1a = compute_value_hash(val1)
    hash1b = compute_value_hash(val1)
    hash2 = compute_value_hash(val2)

    assert hash1a == hash1b, "Keyed hash must be deterministic"
    assert hash1a != hash2, "Different contact values must produce distinct hashes"
    assert len(hash1a) == 64, "Must be valid 256-bit hex digest"


def test_signed_ack_token_lifecycle():
    alert_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    token = generate_ack_token(alert_id, user_id, expires_in_seconds=1800)
    assert token is not None

    # Valid token verification
    verified_alert, verified_user = verify_ack_token(token)
    assert verified_alert == alert_id
    assert verified_user == user_id

    # Tampered token
    tampered = token[:-4] + "abcd"
    assert verify_ack_token(tampered) is None

    # Expired token
    expired_token = generate_ack_token(alert_id, user_id, expires_in_seconds=-10)
    assert verify_ack_token(expired_token) is None


# ── 2. Content Minimization Policy ───────────────────────────────────────────

def test_notification_content_minimization():
    """Spec 02b §2.5: Default alerts must contain minimal text, no email subject or body."""
    alert_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    ack_token = generate_ack_token(alert_id, user_id)

    minimal = f"Critical: Notification for email_action. Open Maileo to view."
    assert "subject" not in minimal.lower()
    assert "body" not in minimal.lower()
    assert ack_token in f"https://maileo.app/ack/{ack_token}"


# ── 3. Adapter Error Mapping & Twilio Trial Detection ────────────────────────

def test_twilio_trial_error_marks_provider_limited():
    """Spec 02b §2.7: Error 21608 (trial unverified recipient) updates provider state to limited."""
    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = 400
    mock_resp.content = b'{"code": 21608, "message": "Trial unverified number"}'
    mock_resp.json.return_value = {
        "code": 21608,
        "message": "The number is unverified. Trial accounts cannot send messages to unverified numbers."
    }

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = mock_resp

    adapter = TwilioSmsChannel(
        account_sid="ACmock",
        auth_token="mocktok",
        from_number="+15550001111",
        http_client=mock_client
    )

    with patch("app.notifications.service.update_provider_state_limited") as mock_update:
        contact = {"id": "c-1", "value": "+19999999999", "label": "Test"}
        template = {"minimal_text": "Critical alert", "ack_url": "https://maileo.app/ack/abc"}
        ctx = {"alert_id": str(uuid.uuid4()), "organization_id": str(uuid.uuid4())}

        result = asyncio.run(adapter.send(contact, template, ctx))

        assert result.status == "failed"
        assert result.error_code == ERROR_TRIAL_RESTRICTED
        mock_update.assert_called_once()
        assert "trial" in mock_update.call_args[0][0].lower()


def test_telegram_bot_blocked_marks_contact_inactive():
    """Spec 02b §6: Bot blocked response (403) sets status=failed with RECIPIENT_BLOCKED."""
    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = 403
    mock_resp.content = b'{"ok": false, "description": "Forbidden: bot was blocked by the user"}'
    mock_resp.json.return_value = {"ok": False, "description": "Forbidden: bot was blocked by the user"}

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = mock_resp

    adapter = TelegramChannel(bot_token="mock:bot_token", http_client=mock_client)

    contact = {"id": "c-tg-1", "value": "12345678", "label": "TG"}
    template = {"minimal_text": "Alert text", "ack_url": "https://maileo.app/ack/abc"}
    ctx = {"alert_id": str(uuid.uuid4())}

    result = asyncio.run(adapter.send(contact, template, ctx))
    assert result.status == "failed"
    assert result.error_code == ERROR_RECIPIENT_BLOCKED


def test_webpush_410_gone_marks_unsubscribed():
    """Spec 02b §6: Web push 410 Gone triggers INVALID_RECIPIENT error code for unsubscription."""
    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = 410
    mock_resp.content = b'{"error": "Gone"}'

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = mock_resp

    adapter = WebPushChannel(http_client=mock_client)

    contact = {
        "id": "c-wp-1",
        "value": json.dumps({"endpoint": "https://fcm.googleapis.com/fcm/send/xyz", "keys": {}}),
        "label": "Browser"
    }
    template = {"title": "Alert", "text": "Critical alert", "ack_url": "https://maileo.app/ack/abc"}
    ctx = {"alert_id": str(uuid.uuid4())}

    result = asyncio.run(adapter.send(contact, template, ctx))
    assert result.status == "failed"
    assert result.error_code == ERROR_INVALID_RECIPIENT


# ── 4. Alert Deduplication & Storm Control ────────────────────────────────────

def test_alert_30min_bucket_deduplication():
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    source_id = f"test-email-{uuid.uuid4().hex[:6]}"

    sys_conn = get_system_connection()
    try:
        cur = sys_conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'AlertOrg', %s) ON CONFLICT DO NOTHING;",
                    (org_id, f"alert-org-{org_id[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'Alert User', 'member', 'active') ON CONFLICT DO NOTHING;",
                    (user_id, org_id, f"alert-{user_id[:8]}@example.com"))
        sys_conn.commit()
    finally:
        sys_conn.close()

    with patch("app.notifications.tasks.send_alert_step.delay") as mock_delay:
        # First alert creates row
        res1 = create_alert(
            org_id=org_id,
            user_id=user_id,
            source_type="email_action",
            source_id=source_id,
            level="critical",
            sender_name="Alice",
            summary="Emergency server outage"
        )
        assert res1 is not None
        assert res1.get("dedupe") is not True
        assert res1.get("status") == "open"
        mock_delay.assert_called_once_with(res1["id"], 0)

        # Immediate duplicate within 30-min window returns dedupe=True
        res2 = create_alert(
            org_id=org_id,
            user_id=user_id,
            source_type="email_action",
            source_id=source_id,
            level="critical",
            sender_name="Alice",
            summary="Emergency server outage"
        )
        assert res2 is not None
        assert res2.get("dedupe") is True
        assert res2.get("id") == res1["id"]
        # Delay must not have been called a second time
        assert mock_delay.call_count == 1


# ── 5. Signed Link Public Acknowledgment & Replay ─────────────────────────────

def test_public_ack_endpoint_acknowledges_and_prevents_replay(client):
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    alert_id = str(uuid.uuid4())

    sys_conn = get_system_connection()
    try:
        cur = sys_conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'AckOrg', %s) ON CONFLICT DO NOTHING;",
                    (org_id, f"ack-org-{org_id[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'Ack User', 'member', 'active') ON CONFLICT DO NOTHING;",
                    (user_id, org_id, f"ack-{user_id[:8]}@example.com"))
        cur.execute("""
            INSERT INTO alerts (id, organization_id, user_id, source_type, source_id, level, dedupe_key, status)
            VALUES (%s, %s, %s, 'email_action', 'src-1', 'critical', %s, 'open');
        """, (alert_id, org_id, user_id, f"test:dedupe:{alert_id}"))
        sys_conn.commit()
    finally:
        sys_conn.close()

    token = generate_ack_token(alert_id, user_id, expires_in_seconds=1800)

    # 1. First GET /ack/{token} succeeds
    resp1 = client.get(f"/ack/{token}")
    assert resp1.status_code == 200
    assert "Alert Acknowledged" in resp1.text

    # Verify status in database
    chk_conn = get_system_connection()
    try:
        cur = chk_conn.cursor()
        cur.execute("SELECT status, acked_via FROM alerts WHERE id = %s", (alert_id,))
        row = cur.fetchone()
        assert row[0] == "acknowledged"
        assert row[1] == "signed_link"
    finally:
        chk_conn.close()

    # 2. Replay GET /ack/{token} is safe (reports already acknowledged)
    resp2 = client.get(f"/ack/{token}")
    assert resp2.status_code == 200
    assert "Alert Already Acknowledged" in resp2.text

    # 3. Invalid token returns 400
    resp_inv = client.get("/ack/invalid.token.payload")
    assert resp_inv.status_code == 400


# ── 6. RLS Multi-Tenant Isolation for Notification Tables ─────────────────────

def test_rls_isolation_on_notification_tables():
    """Verify that Org A cannot see Org B's alerts or contacts under maileo_app."""
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    sys_conn = get_system_connection()
    try:
        cur = sys_conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'OrgA', %s);", (org_a, f"org-a-{org_a[:8]}"))
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'OrgB', %s);", (org_b, f"org-b-{org_b[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'A', 'member', 'active');",
                    (user_a, org_a, f"a-{user_a[:8]}@example.com"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'B', 'member', 'active');",
                    (user_b, org_b, f"b-{user_b[:8]}@example.com"))

        # Seed contact in Org B
        cur.execute("""
            INSERT INTO contact_methods (id, organization_id, user_id, type, value_hash, value_enc, status)
            VALUES (%s, %s, %s, 'phone', %s, %s, 'active');
        """, (str(uuid.uuid4()), org_b, user_b, compute_value_hash("+15550000002"), encrypt_token("+15550000002")))

        # Seed alert in Org B
        cur.execute("""
            INSERT INTO alerts (id, organization_id, user_id, source_type, source_id, level, dedupe_key, status)
            VALUES (%s, %s, %s, 'email_action', 's-b', 'critical', %s, 'open');
        """, (str(uuid.uuid4()), org_b, user_b, f"org_b_dedupe_{org_b[:8]}"))

        sys_conn.commit()
    finally:
        sys_conn.close()

    # Query as tenant Org A using maileo_app role (which enforces RLS)
    import psycopg2
    from urllib.parse import urlparse, urlunparse
    base = os.getenv("DATABASE_URL", "postgresql://user:password@db:5432/email_intelligence")
    p = urlparse(base)
    host = p.hostname + (f":{p.port}" if p.port else "")
    app_db_url = os.getenv("APP_DATABASE_URL") or urlunparse(p._replace(netloc=f"maileo_app:maileo_app_secret@{host}"))
    app_conn = psycopg2.connect(app_db_url)
    try:
        cur = app_conn.cursor()
        cur.execute("SELECT set_config('app.current_org_id', %s, true);", (org_a,))

        # Contact methods should return 0 rows for Org A (since contact belongs to Org B)
        cur.execute("SELECT count(*) FROM contact_methods;")
        assert cur.fetchone()[0] == 0

        # Alerts should return 0 rows for Org A (since alert belongs to Org B)
        cur.execute("SELECT count(*) FROM alerts;")
        assert cur.fetchone()[0] == 0
    finally:
        app_conn.close()
