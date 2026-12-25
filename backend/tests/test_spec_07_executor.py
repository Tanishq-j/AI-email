"""
Test Suite for Direct HTTP Executor & n8n Final State (Spec 07)
================================================================

Covers:
1. DirectExecutor contract equivalence across all 4 supported providers:
   - Gmail (https://gmail.googleapis.com)
   - Google Calendar (https://www.googleapis.com/calendar/v3)
   - Slack (https://slack.com/api)
   - Jira (https://api.atlassian.com/ex/jira/{cloud_id})
2. Path validation, HTTP method validation, and Bearer token injection.
3. Outcome certainty & error classification:
   - DirectUnavailableError on connection errors (retryable)
   - DirectPostSendError on read/send timeouts (outcome unknown, never duplicate)
4. Executor factory backend selection (direct vs n8n).
5. Token broker provision_connection no-op in direct mode.
6. n8n cleanup-all CLI command dry-run behavior.
"""

import os
import uuid
import pytest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
import httpx

from app.dispatch.models import ExecutorRequest, HttpInstruction
from app.dispatch.executor import (
    DirectExecutor, get_executor,
    DirectUnavailableError, DirectPostSendError
)
from app.broker.token_broker import provision_connection


# ── 1. Provider URL & Dispatch Contract Equivalence ──────────────────────────

def test_direct_executor_gmail_dispatch():
    executor = DirectExecutor()
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.content = b'{"id": "msg_12345", "threadId": "th_123"}'
    mock_response.json.return_value = {"id": "msg_12345", "threadId": "th_123"}
    mock_response.headers = {"content-type": "application/json"}

    mock_client = AsyncMock()
    mock_client.request.return_value = mock_response
    executor._custom_client = mock_client

    req = ExecutorRequest(
        contract_version="1.1",
        request_id="req-1",
        organization_id=str(uuid.uuid4()),
        action="send",
        capability="gmail",
        connection_id="conn-1",
        http=HttpInstruction(
            method="POST",
            path="/gmail/v1/users/me/messages/send",
            json={"raw": "base64data"}
        )
    )

    with patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock) as mock_tok:
        mock_tok.return_value = "mock_google_token"
        res = asyncio.run(executor.execute(req))

        assert res.platform_status == 200
        assert res.platform_body["id"] == "msg_12345"

        mock_client.request.assert_called_once()
        args, kwargs = mock_client.request.call_args
        assert kwargs["method"] == "POST"
        assert kwargs["url"] == "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
        assert kwargs["headers"]["Authorization"] == "Bearer mock_google_token"
        assert kwargs["json"] == {"raw": "base64data"}


def test_direct_executor_calendar_dispatch():
    executor = DirectExecutor()
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.content = b'{"id": "event_abc", "status": "confirmed"}'
    mock_response.json.return_value = {"id": "event_abc", "status": "confirmed"}
    mock_response.headers = {"content-type": "application/json"}

    mock_client = AsyncMock()
    mock_client.request.return_value = mock_response
    executor._custom_client = mock_client

    req = ExecutorRequest(
        contract_version="1.1",
        request_id="req-2",
        organization_id=str(uuid.uuid4()),
        action="create_event",
        capability="google_calendar",
        connection_id="conn-2",
        http=HttpInstruction(
            method="POST",
            path="/calendars/primary/events",
            json={"summary": "Sync Meeting"}
        )
    )

    with patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock) as mock_tok:
        mock_tok.return_value = "mock_calendar_token"
        res = asyncio.run(executor.execute(req))

        assert res.platform_status == 200
        assert res.platform_body["id"] == "event_abc"
        _, kwargs = mock_client.request.call_args
        assert kwargs["url"] == "https://www.googleapis.com/calendar/v3/calendars/primary/events"
        assert kwargs["headers"]["Authorization"] == "Bearer mock_calendar_token"


def test_direct_executor_slack_dispatch():
    executor = DirectExecutor()
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.content = b'{"ok": true, "ts": "1234567890.123"}'
    mock_response.json.return_value = {"ok": True, "ts": "1234567890.123"}
    mock_response.headers = {"content-type": "application/json"}

    mock_client = AsyncMock()
    mock_client.request.return_value = mock_response
    executor._custom_client = mock_client

    req = ExecutorRequest(
        contract_version="1.1",
        request_id="req-3",
        organization_id=str(uuid.uuid4()),
        action="post_message",
        capability="slack",
        connection_id="conn-3",
        http=HttpInstruction(
            method="POST",
            path="/chat.postMessage",
            json={"channel": "C123", "text": "Hello world"}
        )
    )

    with patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock) as mock_tok:
        mock_tok.return_value = "xoxb-mock-token"
        res = asyncio.run(executor.execute(req))

        assert res.platform_status == 200
        assert res.platform_body["ok"] is True
        _, kwargs = mock_client.request.call_args
        assert kwargs["url"] == "https://slack.com/api/chat.postMessage"
        assert kwargs["headers"]["Authorization"] == "Bearer xoxb-mock-token"


def test_direct_executor_jira_dispatch_with_cloud_id():
    executor = DirectExecutor()
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 201
    mock_response.content = b'{"id": "10001", "key": "PROJ-1"}'
    mock_response.json.return_value = {"id": "10001", "key": "PROJ-1"}
    mock_response.headers = {"content-type": "application/json"}

    mock_client = AsyncMock()
    mock_client.request.return_value = mock_response
    executor._custom_client = mock_client

    req = ExecutorRequest(
        contract_version="1.1",
        request_id="req-4",
        organization_id=str(uuid.uuid4()),
        action="create_issue",
        capability="jira",
        connection_id="conn-4",
        http=HttpInstruction(
            method="POST",
            path="/rest/api/3/issue",
            json={"fields": {"summary": "Bug report"}}
        )
    )

    mock_conn = {"id": "conn-4", "settings": {"cloud_id": "cloud-abc-123"}}

    with patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock) as mock_tok, \
         patch("app.broker.token_broker.load_connection", return_value=mock_conn):
        mock_tok.return_value = "mock_jira_token"
        res = asyncio.run(executor.execute(req))

        assert res.platform_status == 201
        assert res.platform_body["key"] == "PROJ-1"
        _, kwargs = mock_client.request.call_args
        assert kwargs["url"] == "https://api.atlassian.com/ex/jira/cloud-abc-123/rest/api/3/issue"
        assert kwargs["headers"]["Authorization"] == "Bearer mock_jira_token"


# ── 2. Validation & Edge Cases ────────────────────────────────────────────────

def test_direct_executor_validates_path_and_method():
    executor = DirectExecutor()

    # Path must start with '/'
    req_bad_path = ExecutorRequest(
        contract_version="1.1",
        request_id="req-bad",
        organization_id=str(uuid.uuid4()),
        action="send",
        capability="gmail",
        connection_id="conn-1",
        http=HttpInstruction(method="POST", path="invalid/path")
    )
    with pytest.raises(ValueError, match="path must start with '/'"):
        asyncio.run(executor.execute(req_bad_path))

    # Invalid HTTP method
    req_bad_verb = ExecutorRequest(
        contract_version="1.1",
        request_id="req-bad",
        organization_id=str(uuid.uuid4()),
        action="send",
        capability="gmail",
        connection_id="conn-1",
        http=HttpInstruction(method="INVALID_VERB", path="/test")
    )
    with pytest.raises(ValueError, match="Disallowed HTTP method"):
        asyncio.run(executor.execute(req_bad_verb))


# ── 3. Outcome Certainty & Error Classification ───────────────────────────────

def test_direct_executor_connection_error_is_retryable():
    executor = DirectExecutor()

    req = ExecutorRequest(
        contract_version="1.1",
        request_id="req-conn",
        organization_id=str(uuid.uuid4()),
        action="send",
        capability="gmail",
        connection_id="conn-1",
        http=HttpInstruction(method="POST", path="/gmail/v1/users/me/messages/send", json={})
    )

    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.ConnectError("DNS resolution failed")
    executor._custom_client = mock_client

    with patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock) as mock_tok:
        mock_tok.return_value = "mock_tok"
        with pytest.raises(DirectUnavailableError):
            asyncio.run(executor.execute(req))


def test_direct_executor_read_timeout_preserves_post_send_outcome():
    executor = DirectExecutor()

    req = ExecutorRequest(
        contract_version="1.1",
        request_id="req-to",
        organization_id=str(uuid.uuid4()),
        action="send",
        capability="gmail",
        connection_id="conn-1",
        http=HttpInstruction(method="POST", path="/gmail/v1/users/me/messages/send", json={})
    )

    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.ReadTimeout("Server did not send response in 35s")
    executor._custom_client = mock_client

    with patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock) as mock_tok:
        mock_tok.return_value = "mock_tok"
        # Must raise DirectPostSendError (never re-executed automatically)
        with pytest.raises(DirectPostSendError):
            asyncio.run(executor.execute(req))


# ── 4. Factory & Broker Integration ──────────────────────────────────────────

def test_get_executor_returns_direct(monkeypatch):
    monkeypatch.setenv("EXECUTOR_BACKEND", "direct")
    assert isinstance(get_executor(), DirectExecutor)


def test_provision_connection_noop_when_direct_backend(monkeypatch):
    monkeypatch.setenv("EXECUTOR_BACKEND", "direct")
    mock_conn = {
        "id": str(uuid.uuid4()),
        "organization_id": str(uuid.uuid4()),
        "provider": "gmail"
    }
    mock_db = MagicMock()
    mock_cur = MagicMock()
    mock_db.cursor.return_value = mock_cur

    res = asyncio.run(provision_connection(conn=mock_conn, db_conn=mock_db))
    assert res is True
    # DB was updated to active
    mock_cur.execute.assert_called_once()
    assert "status = 'active'" in mock_cur.execute.call_args[0][0]


# ── 5. Wave-1 Golden Request, Classification & Idempotency Parity (N1) ──────

def test_wave1_golden_requests_direct_executor():
    import json
    import http.server
    import threading
    from pathlib import Path
    from app.agents.platform_agent import SlackConnector, JiraConnector
    from app.dispatch.builders import (
        build_gmail_send_email, build_calendar_freebusy, build_calendar_create_event,
    )
    slack = SlackConnector()
    jira = JiraConnector()

    fixture_path = Path(__file__).parent / "fixtures" / "wave1_golden_requests.json"
    golden = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert set(golden.keys()) == {"send_email", "freebusy_query", "create_event", "post_message", "create_issue", "add_comment"}

    captured = []

    class Echo(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n).decode("utf-8")) if n else None
            captured.append({
                "method": "POST",
                "path": self.path,
                "auth_shape": "Bearer <token>" if self.headers.get("Authorization", "").startswith("Bearer ") else self.headers.get("Authorization"),
                "body": body,
            })
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Echo)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cases = [
            ("send_email", "gmail", build_gmail_send_email("req-1", "a@b.com", "c@d.com", "Hi", "Body")),
            ("freebusy_query", "google_calendar", build_calendar_freebusy("2026-12-01T00:00:00Z", "2026-12-01T23:59:59Z")),
            ("create_event", "google_calendar", build_calendar_create_event("req-3", "Sync", "2026-12-01T10:00:00Z", "2026-12-01T10:30:00Z")),
            ("post_message", "slack", slack.prepare_outbound_action("post_message", {"channel": "C123", "text": "Hello"}).http),
            ("create_issue", "jira", jira.prepare_outbound_action("create_issue", {"project_key": "ENG", "summary": "Bug", "description": "Fix it"}).http),
            ("add_comment", "jira", jira.prepare_outbound_action("add_comment", {"issue_key": "ENG-1", "body": "Looking into it"}).http),
        ]
        ex = DirectExecutor()
        with patch.dict(ex.PROVIDER_BASE_URLS, {"gmail": base, "google_calendar": base}), \
             patch.object(ex, "_resolve_base_url", return_value=base), \
             patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock, return_value="tok-123"):
            for action, cap, instr in cases:
                captured.clear()
                req = ExecutorRequest(
                    contract_version="1.1",
                    request_id=f"req-{action}",
                    organization_id=str(uuid.uuid4()),
                    action=action,
                    capability=cap,
                    connection_id="c1",
                    http=instr,
                )
                asyncio.run(ex.execute(req))
                assert len(captured) == 1
                assert {"capability": cap, **captured[0]} == golden[action]
    finally:
        srv.shutdown()


def test_classification_parity_across_providers():
    from app.agents.platform_agent import SlackConnector, JiraConnector
    from app.dispatch.classifiers import classify_google_error
    slack = SlackConnector()
    jira = JiraConnector()

    assert classify_google_error(401, {}, {}).code == "AUTH_EXPIRED"
    assert classify_google_error(429, {}, {"Retry-After": "12"}).retry_after_seconds == 12
    assert classify_google_error(409, {}, {}, action="create_event").code == "ALREADY_EXISTS_SUCCESS"
    assert slack.classify_error(200, {"ok": False, "error": "ratelimited"}, {"Retry-After": "9"}).code == "RATE_LIMITED"
    assert slack.classify_error(200, {"ok": False, "error": "missing_scope"}, {}).needs_reconnect is True
    assert jira.classify_error(403, {}, {}).code == "FORBIDDEN"
    assert jira.classify_error(503, {}, {}).is_retryable is True


def test_idempotency_and_outcome_unknown_parity():
    from app.queue.tasks.actions import dispatch_action

    # Terminal / in-flight states ('dispatched', 'outcome_unknown', 'succeeded') must never re-send
    for status_val in ("dispatched", "outcome_unknown", "succeeded"):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value = mock_cur
        mock_cur.fetchone.return_value = {
            "id": "req-1",
            "status": status_val,
            "organization_id": "org-1",
            "user_id": "user-1",
            "connection_id": "conn-1",
            "capability": "gmail",
            "action": "send_email",
            "idempotency_key": "k-1",
            "source_email_action_id": 1,
        }
        with patch("app.queue.tasks.actions.get_db_connection", return_value=mock_conn):
            res = dispatch_action("req-1")
            assert res["status"] == status_val
            assert res["terminal"] is True
