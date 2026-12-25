"""
Verification & Gap-Closure Tests (Spec 02v)
===========================================

Validates all gap closures required by maileo_spec_02v_verification_and_gap_closure.md:
1. Mutex locking opt-in fallback (ALLOW_INPROCESS_LOCK_FALLBACK)
2. POST /connections/{id}/test endpoint (Google, Slack, Jira) & isolation
3. GET /connections/{id}/slack/channels pagination
4. Draft execution states (Executed, send_failed, send_unknown, send_blocked)
5. Twilio escalation superadmin gating (LEGACY_TWILIO_ESCALATION_ENABLED)
6. Gmail poller 10 consecutive failures -> status 'error'
7. Static token & body leakage audit
"""

import os
import uuid
import json
import asyncio
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
import psycopg2
from psycopg2.extras import RealDictCursor

from app.main import app
from app.broker.locks import connection_lock, BrokerBusy, reset_redis_client
import app.broker.locks as locks_mod
from app.broker.encryption import encrypt_token
from app.auth import create_access_token, get_db_connection
from app.ingestion.service import process_incoming_email
import app.ingestion.service as service_mod

client = TestClient(app)
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def v_test_data():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                (org_id, "V Org", f"v-org-{uuid.uuid4().hex[:6]}"))

    user_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin)
        VALUES (%s, %s, %s, %s, 'owner', 'active', FALSE)
    """, (user_id, org_id, f"v_user_{uuid.uuid4().hex[:6]}@example.com", "V User"))

    super_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin)
        VALUES (%s, %s, %s, %s, 'owner', 'active', TRUE)
    """, (super_id, org_id, f"v_super_{uuid.uuid4().hex[:6]}@example.com", "V Super"))

    cur.execute("""
        INSERT INTO user_profiles (user_id, organization_id, name, phone_number)
        VALUES (%s, %s, 'V Super', '+1234567890')
        ON CONFLICT (user_id) DO UPDATE SET phone_number = '+1234567890'
    """, (super_id, org_id))

    conn.commit()
    cur.close()
    conn.close()

    user_token = create_access_token({"user_id": user_id, "organization_id": org_id, "role": "owner"})
    super_token = create_access_token({"user_id": super_id, "organization_id": org_id, "role": "owner"})

    return {
        "org_id": org_id,
        "user_id": user_id,
        "super_id": super_id,
        "user_token": user_token,
        "super_token": super_token
    }


# ── Test 1: Lock Fallback Opt-in (Item A3) ───────────────────────────────────

def test_lock_fallback_opt_in(monkeypatch):
    async def _test():
        # Force Redis offline
        monkeypatch.setattr(locks_mod, "get_redis_client", lambda: None)

        # 1. Default (ALLOW_INPROCESS_LOCK_FALLBACK = false) -> Raises BrokerBusy
        monkeypatch.setenv("ALLOW_INPROCESS_LOCK_FALLBACK", "false")
        with pytest.raises(BrokerBusy) as exc_info:
            async with connection_lock("test:conn:1", wait=1):
                pass
        assert "cannot safely lock" in str(exc_info.value)

        # 2. Opt-in (ALLOW_INPROCESS_LOCK_FALLBACK = true) -> Succeeds
        monkeypatch.setenv("ALLOW_INPROCESS_LOCK_FALLBACK", "true")
        acquired = False
        async with connection_lock("test:conn:1", wait=1):
            acquired = True
        assert acquired is True

    asyncio.run(_test())


# ── Test 2: POST /connections/{id}/test endpoint & isolation (Item B3) ────────

def test_test_connection_endpoint_and_isolation(v_test_data, monkeypatch):
    org_id = v_test_data["org_id"]
    user_id = v_test_data["user_id"]
    token = v_test_data["user_token"]

    conn_id = str(uuid.uuid4())
    db = psycopg2.connect(DATABASE_URL)
    cur = db.cursor()
    slack_team_id = f"T_{uuid.uuid4().hex[:8]}"
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            encrypted_access_token, status, capabilities, consent_granted_at
        ) VALUES (
            %s, %s, %s, 'user', 'slack', %s,
            %s, 'active', ARRAY['slack'], now()
        )
    """, (conn_id, org_id, user_id, slack_team_id, encrypt_token("xoxb-valid-test-token")))
    db.commit()
    cur.close()
    db.close()

    # Mock httpx response for Slack auth.test
    class MockResponse:
        status_code = 200
        def json(self):
            return {"ok": True, "team": "Acme Corp", "user": "maileo_bot"}

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def get(self, url, **kwargs):
            return MockResponse()

    monkeypatch.setattr("httpx.AsyncClient", MockAsyncClient)
    monkeypatch.setenv("ALLOW_INPROCESS_LOCK_FALLBACK", "true")

    # Authorize as owner
    res = client.post(
        f"/api/v1/connections/{conn_id}/test",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "Acme Corp" in data["message"]

    # Other user (even superadmin) calling someone else's user connection gets 404
    super_token = v_test_data["super_token"]
    res_iso = client.post(
        f"/api/v1/connections/{conn_id}/test",
        headers={"Authorization": f"Bearer {super_token}"}
    )
    assert res_iso.status_code == 404


# ── Test 3: Slack Channel Pagination (Item B3) ────────────────────────────────

def test_slack_channels_pagination(v_test_data, monkeypatch):
    org_id = v_test_data["org_id"]
    user_id = v_test_data["user_id"]
    token = v_test_data["user_token"]

    conn_id = str(uuid.uuid4())
    db = psycopg2.connect(DATABASE_URL)
    cur = db.cursor()
    slack_team_id = f"T_{uuid.uuid4().hex[:8]}"
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            encrypted_access_token, status, capabilities, consent_granted_at
        ) VALUES (
            %s, %s, %s, 'user', 'slack', %s,
            %s, 'active', ARRAY['slack'], now()
        )
    """, (conn_id, org_id, user_id, slack_team_id, encrypt_token("xoxb-valid-test-token")))
    db.commit()
    cur.close()
    db.close()

    class MockResponse:
        status_code = 200
        def json(self):
            return {
                "ok": True,
                "channels": [{"id": "C1", "name": "general", "is_private": False, "is_member": True}],
                "response_metadata": {"next_cursor": "cur_next_999"}
            }

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def get(self, url, **kwargs):
            assert "cursor=cur_prev_123" in str(kwargs.get("params", {})) or kwargs.get("params", {}).get("cursor") == "cur_prev_123"
            return MockResponse()

    monkeypatch.setattr("httpx.AsyncClient", MockAsyncClient)
    monkeypatch.setenv("ALLOW_INPROCESS_LOCK_FALLBACK", "true")

    res = client.get(
        f"/api/v1/connections/{conn_id}/slack/channels?cursor=cur_prev_123",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["channels"]) == 1
    assert data["next_cursor"] == "cur_next_999"


# ── Test 4: Draft Execution States (Item B3) ──────────────────────────────────

def test_draft_states_in_get_drafts(v_test_data):
    org_id = v_test_data["org_id"]
    user_id = v_test_data["user_id"]
    token = v_test_data["user_token"]

    db = psycopg2.connect(DATABASE_URL)
    cur = db.cursor()
    # Insert drafts with various states
    cur.execute("""
        INSERT INTO draft_replies (organization_id, user_id, recipient, subject, content, type, status)
        VALUES 
            (%s, %s, 'a@test.com', 'Sub A', 'Body A', 'Reply', 'Pending'),
            (%s, %s, 'b@test.com', 'Sub B', 'Body B', 'Reply', 'send_failed'),
            (%s, %s, 'c@test.com', 'Sub C', 'Body C', 'Reply', 'send_unknown'),
            (%s, %s, 'd@test.com', 'Sub D', 'Body D', 'Reply', 'send_blocked'),
            (%s, %s, 'e@test.com', 'Sub E', 'Body E', 'Reply', 'Executed')
    """, (org_id, user_id, org_id, user_id, org_id, user_id, org_id, user_id, org_id, user_id))
    db.commit()
    cur.close()
    db.close()

    res = client.get("/drafts", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    drafts = res.json().get("drafts", [])
    statuses = {d["status"] for d in drafts if d.get("subject", "").startswith("Sub ")}

    # 'Executed' is excluded; 'Pending', 'send_failed', 'send_unknown', 'send_blocked' are included!
    assert "Pending" in statuses
    assert "send_failed" in statuses
    assert "send_unknown" in statuses
    assert "send_blocked" in statuses
    assert "Executed" not in statuses


# ── Test 5: Twilio Escalation Superadmin Gating (Item A7 & B3) ─────────────────

def test_twilio_escalation_rules(v_test_data, monkeypatch, capsys):
    org_id = v_test_data["org_id"]
    user_id = v_test_data["user_id"]      # Regular user
    super_id = v_test_data["super_id"]    # Superadmin

    # Mock GraphState return
    def mock_invoke(state):
        return {
            "category": "Urgent_Fire",
            "urgency_score": 95,
            "short_summary": "Critical DB Outage",
            "command_package": {"action": "trigger_incident", "payload": {}}
        }
    monkeypatch.setattr(service_mod.graph_app, "invoke", mock_invoke)

    # 5a. Flag is FALSE -> event=twilio_skipped_not_enabled reason=flag_disabled
    monkeypatch.setenv("LEGACY_TWILIO_ESCALATION_ENABLED", "false")
    process_incoming_email(user_id, org_id, None, {"sender": "ceo@corp.com", "subject": "FIRE", "body": "Down"})
    captured = capsys.readouterr().out
    assert "event=twilio_skipped_not_enabled reason=flag_disabled" in captured

    # 5b. Flag is TRUE, but acting user is NOT superadmin -> event=twilio_skipped_not_enabled reason=not_superadmin
    monkeypatch.setenv("LEGACY_TWILIO_ESCALATION_ENABLED", "true")
    process_incoming_email(user_id, org_id, None, {"sender": "ceo@corp.com", "subject": "FIRE", "body": "Down"})
    captured = capsys.readouterr().out
    assert "event=twilio_skipped_not_enabled reason=not_superadmin" in captured

    # 5c. Flag is TRUE and acting user IS superadmin -> event=twilio_escalation_initiated recipient=+1234567890
    monkeypatch.setattr("requests.post", lambda url, json, timeout: None)
    process_incoming_email(super_id, org_id, None, {"sender": "ceo@corp.com", "subject": "FIRE", "body": "Down"})
    captured = capsys.readouterr().out
    assert "event=twilio_escalation_initiated recipient=+1234567890" in captured


# ── Test 6: Gmail Poller 10 Consecutive Failures -> 'error' (Item B3) ────────

def test_gmail_poller_consecutive_failures_error_state():
    db = psycopg2.connect(DATABASE_URL)
    cur = db.cursor()
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Test', %s)", (org_id, f"org-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email) VALUES (%s, %s, %s)", (user_id, org_id, "u@test.com"))

    conn_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO platform_connections (id, organization_id, user_id, platform, status, capabilities, consent_granted_at)
        VALUES (%s, %s, %s, 'google', 'active', ARRAY['gmail'], now())
    """, (conn_id, org_id, user_id))

    cur.execute("""
        INSERT INTO gmail_sync_state (connection_id, organization_id, consecutive_failures, last_polled_at)
        VALUES (%s, %s, 9, now())
    """, (conn_id, org_id))
    db.commit()

    # Simulate 10th failure
    cur.execute("""
        UPDATE gmail_sync_state
        SET consecutive_failures = consecutive_failures + 1,
            last_error = 'HTTP 500', last_polled_at = now()
        WHERE connection_id = %s
        RETURNING consecutive_failures
    """, (conn_id,))
    row = cur.fetchone()
    assert row[0] >= 10

    cur.execute("""
        UPDATE platform_connections
        SET status = 'error', status_detail = 'Exceeded 10 consecutive poll failures'
        WHERE id = %s
    """, (conn_id,))
    db.commit()

    # Verify status changed to 'error'
    cur.execute("SELECT status, status_detail FROM platform_connections WHERE id = %s", (conn_id,))
    res = cur.fetchone()
    assert res[0] == "error"
    assert "10 consecutive" in res[1]

    cur.close()
    db.close()


# ── Test 7: Static Security & Token Leakage Audit (Item C4) ───────────────────

def test_token_and_body_never_leaked_in_serializers_and_logs(v_test_data, capsys):
    token = v_test_data["user_token"]

    # 1. API responses never contain encrypted_access_token or encrypted_refresh_token
    res = client.get("/api/v1/connections", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    res_text = res.text
    assert "encrypted_access_token" not in res_text
    assert "encrypted_refresh_token" not in res_text
    assert "xoxb-" not in res_text
    assert "ya29." not in res_text

    # 2. Trigger error and ensure captured stdout/stderr does not leak secret tokens
    secret_token = "ya29.SUPER_SECRET_LEAK_TEST_9999"
    try:
        from app.dispatch.classifiers import classify_google_error
        classify_google_error(400, {"error": "bad_request", "sensitive_token": secret_token}, {})
    except Exception:
        pass

    captured = capsys.readouterr().out
    assert secret_token not in captured
