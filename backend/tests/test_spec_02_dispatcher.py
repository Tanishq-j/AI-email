"""
Unit Tests for Spec 02 §11: Dispatcher, Contract v1.1, Builders & Classifiers
=============================================================================
"""

import os
import uuid
import json
import base64
import hashlib
import pytest
import asyncio
import psycopg2
from psycopg2.extras import RealDictCursor

from app.dispatch.adf import text_to_adf
from app.agents.platform_agent import SlackConnector, JiraConnector
from app.dispatch.builders import (
    build_gmail_send_email,
    build_calendar_create_event,
    build_calendar_freebusy,
    build_calendar_deterministic_event_id,
)
from app.dispatch.classifiers import classify_google_error
from app.dispatch.models import HttpInstruction, RawPlatformResponse, ExecutorRequest
from app.dispatch.dispatcher import dispatch_action
from app.broker.encryption import encrypt_token

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


def test_adf_converter():
    text = "Hello team,\n\nThis is an urgent blocker.\nPlease review ASAP."
    adf = text_to_adf(text)
    assert adf["version"] == 1
    assert adf["type"] == "doc"
    assert len(adf["content"]) == 2  # 2 paragraphs
    p1 = adf["content"][0]
    assert p1["type"] == "paragraph"
    assert p1["content"][0]["text"] == "Hello team,"
    p2 = adf["content"][1]
    assert any(n["type"] == "hardBreak" for n in p2["content"])

    # Empty text handling
    empty_adf = text_to_adf("")
    assert empty_adf["type"] == "doc"
    assert len(empty_adf["content"]) >= 1


def test_gmail_mime_builder_and_injection_rejection():
    # 1. Valid email build
    instr = build_gmail_send_email(
        request_id="req-123",
        from_email="me@company.com",
        to_email="client@example.com",
        subject="Meeting Followup",
        body="Here are the notes from our discussion.",
        thread_id="th-999"
    )
    assert instr.method == "POST"
    assert instr.path == "/gmail/v1/users/me/messages/send"
    assert "raw" in instr.json
    assert instr.json["threadId"] == "th-999"

    # Decode MIME from base64url
    raw_b64 = instr.json["raw"]
    padding = "=" * ((4 - len(raw_b64) % 4) % 4)
    mime_bytes = base64.urlsafe_b64decode((raw_b64 + padding).encode("ascii"))
    mime_str = mime_bytes.decode("utf-8")
    assert "Subject: Meeting Followup" in mime_str
    assert "To: client@example.com" in mime_str
    assert "Here are the notes" in mime_str

    # 2. CRLF injection in subject must raise ValueError
    with pytest.raises(ValueError):
        build_gmail_send_email(
            request_id="req-123",
            from_email="me@company.com",
            to_email="client@example.com",
            subject="Injected\r\nBcc: evil@hacker.com",
            body="Body"
        )


def test_calendar_deterministic_event_id():
    req_id = str(uuid.uuid4())
    event_id_1 = build_calendar_deterministic_event_id(req_id)
    event_id_2 = build_calendar_deterministic_event_id(req_id)

    # Determinism
    assert event_id_1 == event_id_2
    assert len(event_id_1) <= 32
    assert len(event_id_1) >= 26
    # Valid base32hex chars: [0-9a-v]
    valid_chars = set("0123456789abcdefghijklmnopqrstuv")
    assert all(c in valid_chars for c in event_id_1)

    # Different request_id yields different event_id
    diff_id = build_calendar_deterministic_event_id(str(uuid.uuid4()))
    assert diff_id != event_id_1


def test_classifiers_table_driven():
    # Google Classifier
    # 401
    c401 = classify_google_error(401, {}, {})
    assert c401.code == "AUTH_EXPIRED"
    assert c401.needs_force_refresh is True

    # 409 on create_event -> ALREADY_EXISTS_SUCCESS
    c409 = classify_google_error(409, {}, {}, action="create_event")
    assert c409.code == "ALREADY_EXISTS_SUCCESS"

    # 429
    c429 = classify_google_error(429, {}, {"retry-after": "12"})
    assert c429.code == "RATE_LIMITED"
    assert c429.retry_after_seconds == 12

    # 403 userRateLimit
    c403_rate = classify_google_error(403, {"error": {"errors": [{"reason": "userRateLimit"}]}}, {})
    assert c403_rate.code == "RATE_LIMITED"

    # 403 insufficientPermissions
    c403_scope = classify_google_error(403, {"error": {"errors": [{"reason": "insufficientPermissions"}]}}, {})
    assert c403_scope.code == "SCOPE_MISSING"

    # Slack Classifier
    slack = SlackConnector()
    # 200 + ok:false with invalid_auth
    cs_auth = slack.classify_error(200, {"ok": False, "error": "invalid_auth"}, {})
    assert cs_auth.code == "AUTH_EXPIRED"
    assert cs_auth.needs_reconnect is True

    # 200 + ok:false with channel_not_found
    cs_payload = slack.classify_error(200, {"ok": False, "error": "channel_not_found"}, {})
    assert cs_payload.code == "INVALID_PAYLOAD"

    # Jira Classifier
    jira = JiraConnector()
    # 403
    cj_forb = jira.classify_error(403, {}, {})
    assert cj_forb.code == "FORBIDDEN"

    # 400
    cj_inv = jira.classify_error(400, {}, {})
    assert cj_inv.code == "INVALID_PAYLOAD"


def test_dispatcher_idempotency_and_state_machine():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, "Test Org", f"org-{org_id[:8]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))

    # Active Google connection
    tok = "access-1"
    tok_hash = hashlib.sha256(tok.encode()).hexdigest()[:16]
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            capabilities, encrypted_access_token, encrypted_refresh_token,
            status, consent_granted_at, n8n_credential_id, n8n_synced_token_hash
        ) VALUES (
            %s, %s, %s, 'user', 'google', 'google-ext',
            ARRAY['gmail'], %s, %s,
            'active', now(), 'cred-123', %s
        )
    """, (conn_id, org_id, user_id, encrypt_token(tok), encrypt_token("refresh-1"), tok_hash))

    # Provisioned workflow
    cur.execute("""
        INSERT INTO provisioned_workflows (
            organization_id, connection_id, capability, n8n_workflow_id,
            template_version, webhook_path, status
        ) VALUES (
            %s, %s, 'gmail', 'wf-test-1', 'ver123', 'mx-test-path', 'active'
        )
    """, (org_id, conn_id))

    class MockExecutor:
        def __init__(self):
            self.calls = 0

        async def execute(self, req: ExecutorRequest, webhook_path: str):
            self.calls += 1
            return RawPlatformResponse(
                contract_version="1.1",
                request_id=req.request_id,
                platform_status=200,
                platform_body={"id": "msg_gmail_999", "threadId": "th_888"}
            )

    mock_exec = MockExecutor()
    idem_key = f"email_123:send_email:{uuid.uuid4().hex[:6]}"
    instr = HttpInstruction(method="POST", path="/gmail/v1/users/me/messages/send", json={"raw": "abc"})

    async def _run():
        # 1. First dispatch -> succeeds
        res1 = await dispatch_action(
            org_id, user_id, "gmail", "send_email", "EXECUTE",
            idem_key, instr, executor=mock_exec
        )
        assert res1["status"] == "succeeded"
        assert res1["external_ids"]["gmail_message_id"] == "msg_gmail_999"
        assert mock_exec.calls == 1

        # 2. Second dispatch with identical idempotency_key -> returns stored result without re-executing
        res2 = await dispatch_action(
            org_id, user_id, "gmail", "send_email", "EXECUTE",
            idem_key, instr, executor=mock_exec
        )
        assert res2["status"] == "succeeded"
        assert res2["external_ids"]["gmail_message_id"] == "msg_gmail_999"
        # Mock executor call count must still be 1! (Zero double-sending!)
        assert mock_exec.calls == 1

    asyncio.run(_run())

    # Clean up
    cur.execute("DELETE FROM action_requests WHERE organization_id = %s", (org_id,))
    cur.execute("DELETE FROM provisioned_workflows WHERE organization_id = %s", (org_id,))
    cur.execute("DELETE FROM platform_connections WHERE organization_id = %s", (org_id,))
    cur.execute("DELETE FROM users WHERE organization_id = %s", (org_id,))
    cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
    conn.close()
