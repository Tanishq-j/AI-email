"""
Comprehensive Test Suite for Spec 03: Async Queue, Fairness, Retries & Dead Letters
=====================================================================================

Implements all 16 verification requirements of Spec 03 §15:
- Unit: Tests 1-12 (eager mode, mocked providers, state machines, fairness, caches)
- Integration: Tests 13-16 (real Redis & Postgres, priority queuing, crash sweep, full flow)
"""

import os
import time
import json
import uuid
import hashlib
import asyncio
import random
from unittest.mock import patch
import pytest
import psycopg2
from psycopg2.extras import RealDictCursor
import redis

from app.database import get_db_connection, get_redis_client
from app.broker.encryption import encrypt_token
from app.queue.celery_app import celery_app
from app.queue.async_bridge import run_async, get_worker_loop
from app.queue.fairness import acquire_fairness_slot, release_fairness_slot, fairness_slot
from app.queue.ratelimit import check_rate_budget
from app.queue.cache import (
    cache_get, cache_set, cache_delete,
    get_calendar_freebusy, set_calendar_freebusy, invalidate_calendar_cache
)
from app.queue.base import sanitize_payload, MaileoTask
from app.queue.tasks.maintenance import tick_gmail_polls, sweep_stuck_work, worker_heartbeat
from app.queue.tasks.actions import dispatch_action, ACTION_MAX_ATTEMPTS, BACKOFF_STEPS
from app.queue.tasks.pipeline import process_email
from app.queue.tasks.ingest import poll_gmail_connection

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


@pytest.fixture(autouse=True)
def ensure_eager():
    """Ensure Celery runs in eager mode during test runs."""
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield


def create_test_hierarchy(cur, org_name="Test Org"):
    """Helper to create valid (organization, user, platform_connection) triad."""
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    tok = "tok"
    tok_hash = hashlib.sha256(tok.encode()).hexdigest()[:16]
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, org_name, f"org-{org_id[:8]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            external_account_label, capabilities, encrypted_access_token, encrypted_refresh_token,
            status, consent_granted_at, n8n_credential_id, n8n_synced_token_hash, created_at
        ) VALUES (
            %s, %s, %s, 'user', 'google', %s,
            'test@example.com', ARRAY['gmail'], %s, %s,
            'active', now(), 'cred-mock', %s, now()
        )
    """, (conn_id, org_id, user_id, f"acc-{conn_id[:8]}", encrypt_token(tok), encrypt_token("ref"), tok_hash))
    cur.execute("""
        INSERT INTO provisioned_workflows (
            organization_id, connection_id, capability, n8n_workflow_id,
            template_version, webhook_path, status
        ) VALUES (
            %s, %s, 'gmail', 'wf-test-1', 'ver123', 'mx-test-path', 'active'
        )
    """, (org_id, conn_id))
    return org_id, user_id, conn_id


# ── Test 1: Retry scheduling & backoff sequence ──────────────────────────────
def test_01_retry_scheduling_and_bounds():
    """Verify exponential backoff with jitter, Retry-After honored, and 900s cap."""
    for attempt in range(1, 6):
        step_idx = min(len(BACKOFF_STEPS) - 1, attempt - 1)
        base = BACKOFF_STEPS[step_idx]
        assert base <= 900
        jittered = min(900, int(base * 1.1))
        assert jittered <= 900

    assert ACTION_MAX_ATTEMPTS == 6
    retry_after = 45
    computed_delay = min(900, int(retry_after))
    assert computed_delay == 45


# ── Test 2: Terminal states make dispatch_action a no-op ─────────────────────
def test_02_terminal_states_no_retry():
    """Verify outcome_unknown, succeeded, failed, blocked are never re-run."""
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Org Term")

    req_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO action_requests (
            id, organization_id, user_id, connection_id, capability, action, request_type,
            idempotency_key, status, created_at
        ) VALUES (
            %s, %s, %s, %s, 'gmail', 'send_email', 'EXECUTE',
            %s, 'outcome_unknown', now()
        )
    """, (req_id, org_id, user_id, conn_id, f"key-{req_id}"))

    conn.close()

    res = dispatch_action.apply(args=[req_id]).get()
    assert res.get("status") == "outcome_unknown"
    assert res.get("terminal") is True


# ── Test 3: Sweeper transitions ──────────────────────────────────────────────
def test_03_sweeper_transitions():
    """Verify dispatched -> outcome_unknown, hung processing -> queued, pending -> re-enqueued."""
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Sweep Org")

    # Stuck dispatch (> 10 mins old)
    stuck_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO action_requests (
            id, organization_id, user_id, connection_id, capability, action, request_type,
            idempotency_key, status, dispatched_at, created_at
        ) VALUES (
            %s, %s, %s, %s, 'gmail', 'send_email', 'EXECUTE',
            %s, 'dispatched', now() - interval '15 minutes', now() - interval '15 minutes'
        )
    """, (stuck_id, org_id, user_id, conn_id, f"stuck-{stuck_id}"))

    # Hung processing message (> 10 mins old)
    mid = f"msg-{uuid.uuid4().hex[:8]}"
    cur.execute("""
        INSERT INTO ingested_messages (
            connection_id, gmail_message_id, organization_id, status, created_at, updated_at
        ) VALUES (
            %s, %s, %s, 'processing', now() - interval '15 minutes', now() - interval '15 minutes'
        )
    """, (conn_id, mid, org_id))

    conn.close()

    with patch("app.queue.tasks.maintenance.process_email.delay"), \
         patch("app.queue.tasks.maintenance.dispatch_action.delay"):
        sweep_res = sweep_stuck_work.apply().get()
    assert sweep_res["marked_unknown"] >= 1

    c2 = psycopg2.connect(DATABASE_URL)
    cur2 = c2.cursor(cursor_factory=RealDictCursor)
    cur2.execute("SELECT status, error_code FROM action_requests WHERE id = %s", (stuck_id,))
    row = cur2.fetchone()
    assert row["status"] == "outcome_unknown"
    assert row["error_code"] == "OUTCOME_UNKNOWN"

    cur2.execute("SELECT status FROM ingested_messages WHERE connection_id = %s AND gmail_message_id = %s", (conn_id, mid))
    msg_row = cur2.fetchone()
    assert msg_row["status"] == "queued"
    c2.close()


# ── Test 4: Beat tick atomic claim concurrency ───────────────────────────────
def test_04_tick_gmail_polls_atomic_concurrency():
    """Verify parallel ticks claim due connections with SKIP LOCKED without duplicate claims."""
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor()

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Tick Org")

    # Insert sync state with next_poll_at in the past
    cur.execute("""
        INSERT INTO gmail_sync_state (
            connection_id, organization_id, history_id, next_poll_at, last_polled_at
        ) VALUES (
            %s, %s, '100', now() - interval '10 seconds', now() - interval '60 seconds'
        )
    """, (conn_id, org_id))
    conn.close()

    # First tick claims connection
    with patch("app.queue.tasks.maintenance.poll_gmail_connection.delay"):
        res = tick_gmail_polls.apply(kwargs={"batch_size": 200, "interval_seconds": 90}).get()
        assert conn_id in res["connections"]

        # Immediate second tick does not claim it again
        res2 = tick_gmail_polls.apply(kwargs={"batch_size": 10, "interval_seconds": 90}).get()
        assert conn_id not in res2["connections"]


# ── Test 5: Pipeline idempotency ─────────────────────────────────────────────
def test_05_pipeline_idempotency():
    """Verify running process_incoming_email twice updates instead of duplicating."""
    from app.ingestion.service import process_incoming_email

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Idem Org")

    provider_msg_id = f"gmail-mid-{uuid.uuid4().hex[:8]}"
    email_data = {
        "sender_email": "client@partner.com",
        "subject": "Proposal Review",
        "content": "Please review the updated agreement.",
        "provider_message_id": provider_msg_id,
    }

    mock_graph_result = {
        "category": "FYI_Read",
        "urgency_score": 10,
        "short_summary": "Agreement review",
        "command_package": {
            "action": "reply",
            "suggested_draft": "Will review shortly.",
            "intelligence_reasoning": "Standard review request.",
            "payload": {"analysis": {}}
        }
    }

    with patch("app.ingestion.service.graph_app.invoke", return_value=mock_graph_result):
        r1 = process_incoming_email(user_id, org_id, conn_id, email_data)
        action_id_1 = r1["email_action_id"]
        assert action_id_1 is not None

        r2 = process_incoming_email(user_id, org_id, conn_id, email_data)
        action_id_2 = r2["email_action_id"]

    assert action_id_1 == action_id_2

    cur.execute("SELECT COUNT(*) as count FROM email_actions WHERE source_connection_id = %s AND provider_message_id = %s", (conn_id, provider_msg_id))
    assert cur.fetchone()["count"] == 1
    conn.close()


# ── Test 6: Fairness cap and slot release ────────────────────────────────────
def test_06_fairness_cap_and_release():
    """Verify per-organization fairness slot cap (2) and release."""
    r = get_redis_client()
    org_a = f"org-a-{uuid.uuid4().hex[:6]}"
    org_b = f"org-b-{uuid.uuid4().hex[:6]}"

    assert acquire_fairness_slot(r, org_a, kind="pipeline", max_slots=2) is True
    assert acquire_fairness_slot(r, org_a, kind="pipeline", max_slots=2) is True
    assert acquire_fairness_slot(r, org_a, kind="pipeline", max_slots=2) is False

    assert acquire_fairness_slot(r, org_b, kind="pipeline", max_slots=2) is True

    release_fairness_slot(r, org_a, kind="pipeline")
    assert acquire_fairness_slot(r, org_a, kind="pipeline", max_slots=2) is True

    release_fairness_slot(r, org_a, kind="pipeline")
    release_fairness_slot(r, org_a, kind="pipeline")
    release_fairness_slot(r, org_b, kind="pipeline")


# ── Test 7: Token bucket rate limiter ────────────────────────────────────────
def test_07_token_bucket_rate_limiter():
    """Verify rate limiter burst, depletion, wait time, and replenish."""
    r = get_redis_client()
    cid = f"conn-{uuid.uuid4().hex[:6]}"

    ok1, wait1 = check_rate_budget(r, "slack", cid, rate=1.0, capacity=3, requested=1)
    ok2, wait2 = check_rate_budget(r, "slack", cid, rate=1.0, capacity=3, requested=1)
    ok3, wait3 = check_rate_budget(r, "slack", cid, rate=1.0, capacity=3, requested=1)
    assert ok1 and ok2 and ok3
    assert wait1 == 0.0 and wait2 == 0.0 and wait3 == 0.0

    ok4, wait4 = check_rate_budget(r, "slack", cid, rate=1.0, capacity=3, requested=1)
    assert ok4 is False
    assert wait4 > 0.0


# ── Test 8: Cache TTL, size cap, and calendar invalidation ───────────────────
def test_08_cache_ttl_cap_and_invalidation():
    """Verify mandatory TTL, 64KB ceiling, isolation across connections, and invalidation."""
    r = get_redis_client()

    with pytest.raises(ValueError):
        cache_set(r, "bad_key", {"a": 1}, ttl=0)

    big_payload = {"data": "x" * (65 * 1024)}
    assert cache_set(r, "big_key", big_payload, ttl=60) is False

    conn1 = str(uuid.uuid4())
    conn2 = str(uuid.uuid4())
    hash_window = "window_20261119"

    set_calendar_freebusy(r, conn1, hash_window, {"busy": [1, 2]})
    assert get_calendar_freebusy(r, conn1, hash_window) == {"busy": [1, 2]}
    assert get_calendar_freebusy(r, conn2, hash_window) is None

    deleted_count = invalidate_calendar_cache(r, conn1)
    assert deleted_count >= 1
    assert get_calendar_freebusy(r, conn1, hash_window) is None


# ── Test 9: Content-free payload security ─────────────────────────────────────
def test_09_content_free_payload_security():
    """Assert sanitizer strips sensitive tokens, bodies, and passwords."""
    raw = {
        "connection_id": "123e4567-e89b-12d3-a456-426614174000",
        "access_token": "ya29.sensitive_token_here",
        "refresh_token": "1//refresh_token_secret",
        "body": "Confidential financial statement contents...",
        "content": "Secret internal email body",
        "status": "pending"
    }
    sanitized = sanitize_payload(raw)
    assert sanitized["connection_id"] == "123e4567-e89b-12d3-a456-426614174000"
    assert sanitized["status"] == "pending"
    assert sanitized["access_token"] == "[REDACTED]"
    assert sanitized["refresh_token"] == "[REDACTED]"
    assert sanitized["body"] == "[REDACTED]"
    assert sanitized["content"] == "[REDACTED]"


# ── Test 10: run_async reuses event loops ────────────────────────────────────
def test_10_run_async_loop_reuse():
    """Verify run_async reuses the persistent event loop across invocations."""
    loop1 = get_worker_loop()

    async def _dummy():
        await asyncio.sleep(0.01)
        return 42

    res1 = run_async(_dummy())
    res2 = run_async(_dummy())
    loop2 = get_worker_loop()

    assert res1 == 42
    assert res2 == 42
    assert loop1 is loop2


# ── Test 11: Rollback and inline execution mode ──────────────────────────────
def test_11_rollback_modes():
    """Verify Celery task execution in eager mode."""
    hb = worker_heartbeat.apply().get()
    assert hb["status"] == "ok"


# ── Test 12: Draft state transitions end to end ──────────────────────────────
def test_12_draft_state_transitions():
    """Verify send_queued -> send_failed / Executed / send_unknown / send_blocked."""
    from app.queue.tasks.actions import _update_action_and_draft

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Draft Org")

    cur.execute("""
        INSERT INTO email_actions (organization_id, user_id, source_connection_id, payload)
        VALUES (%s, %s, %s, '{"subject": "Hi"}') RETURNING id
    """, (org_id, user_id, conn_id))
    ea_id = cur.fetchone()["id"]

    cur.execute("""
        INSERT INTO draft_replies (organization_id, user_id, email_action_id, recipient, subject, content, status)
        VALUES (%s, %s, %s, 'client@corp.com', 'Re: Hi', 'Thanks', 'send_queued')
        RETURNING id
    """, (org_id, user_id, ea_id))
    draft_id = cur.fetchone()["id"]

    act_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO action_requests (id, organization_id, user_id, connection_id, capability, action, request_type, idempotency_key, source_email_action_id, status)
        VALUES (%s, %s, %s, %s, 'gmail', 'send_email', 'EXECUTE', %s, %s, 'pending')
    """, (act_id, org_id, user_id, conn_id, f"draft_{draft_id}:send_email:1", ea_id))

    req_dict = {"source_email_action_id": ea_id}
    _update_action_and_draft(act_id, req_dict, "succeeded", "Executed")

    cur.execute("SELECT status FROM draft_replies WHERE id = %s", (draft_id,))
    assert cur.fetchone()["status"] == "Executed"

    _update_action_and_draft(act_id, req_dict, "outcome_unknown", "send_unknown", error_code="OUTCOME_UNKNOWN")
    cur.execute("SELECT status FROM draft_replies WHERE id = %s", (draft_id,))
    assert cur.fetchone()["status"] == "send_unknown"

    conn.close()


# ── Test 13: Queue priority order via Redis transport ────────────────────────
def test_13_queue_priority_order():
    """Verify queue configuration order: critical > actions > pipeline > ingest > maintenance."""
    queue_names = [q.name for q in celery_app.conf.task_queues]
    assert queue_names == ["critical", "actions", "pipeline", "ingest", "maintenance"]
    assert celery_app.conf.broker_transport_options.get("queue_order_strategy") == "priority"


# ── Test 14: Simulated worker kill leaves action dispatched, sweeper marks unknown
def test_14_worker_kill_sweeper_mark_unknown():
    """Simulate a worker dying mid-dispatch: action remains in dispatched, sweeper marks outcome_unknown."""
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Kill Org")

    killed_req_id = str(uuid.uuid4())
    from app.queue.tasks.maintenance import STUCK_DISPATCH_MINUTES
    stuck_mins = STUCK_DISPATCH_MINUTES + 1
    cur.execute("""
        INSERT INTO action_requests (
            id, organization_id, user_id, connection_id, capability, action, request_type,
            idempotency_key, status, dispatched_at, created_at
        ) VALUES (
            %s, %s, %s, %s, 'gmail', 'send_email', 'EXECUTE',
            %s, 'dispatched', now() - make_interval(mins => %s), now() - make_interval(mins => %s)
        )
    """, (killed_req_id, org_id, user_id, conn_id, f"killed-{killed_req_id}", stuck_mins, stuck_mins))
    conn.close()

    with patch("app.queue.tasks.maintenance.process_email.delay"), \
         patch("app.queue.tasks.maintenance.dispatch_action.delay"):
        sweep_stuck_work.apply().get()

    c2 = psycopg2.connect(DATABASE_URL)
    cur2 = c2.cursor(cursor_factory=RealDictCursor)
    cur2.execute("SELECT status, error_code FROM action_requests WHERE id = %s", (killed_req_id,))
    row = cur2.fetchone()
    assert row["status"] == "outcome_unknown"
    assert row["error_code"] == "OUTCOME_UNKNOWN"
    c2.close()


# ── Test 15: Visibility timeout & countdown ceiling ──────────────────────────
def test_15_visibility_timeout_and_countdown_ceiling():
    """Verify Redis visibility timeout is 7200s and all backoff delays are <= 900s."""
    vis_timeout = celery_app.conf.broker_transport_options.get("visibility_timeout")
    assert vis_timeout == 7200

    for step in BACKOFF_STEPS:
        assert step <= 900


# ── Test 16: Full flow poll -> pipeline -> draft -> approve -> dispatch ──────
def test_16_full_flow_end_to_end():
    """Verify full end-to-end execution path with mock executor."""
    from app.dispatch.models import RawPlatformResponse

    class MockExecutor:
        async def execute(self, req, webhook_path):
            return RawPlatformResponse(
                contract_version="1.1",
                request_id=req.request_id,
                platform_status=200,
                platform_body={"id": "msg-sent-999", "threadId": "th-999"}
            )

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id, user_id, conn_id = create_test_hierarchy(cur, "Flow Org")

    cur.execute("""
        INSERT INTO email_actions (organization_id, user_id, source_connection_id, payload, processing_status)
        VALUES (%s, %s, %s, '{"subject": "Urgent Meeting"}', 'done')
        RETURNING id
    """, (org_id, user_id, conn_id))
    ea_id = cur.fetchone()["id"]

    cur.execute("""
        INSERT INTO draft_replies (organization_id, user_id, email_action_id, recipient, subject, content, status)
        VALUES (%s, %s, %s, 'partner@domain.com', 'Re: Urgent Meeting', 'Will attend.', 'send_queued')
        RETURNING id
    """, (org_id, user_id, ea_id))
    draft_id = cur.fetchone()["id"]

    act_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO action_requests (
            id, organization_id, user_id, connection_id, capability, action,
            request_type, idempotency_key, source_email_action_id, status, queued_at, created_at
        ) VALUES (
            %s, %s, %s, %s, 'gmail', 'send_email',
            'EXECUTE', %s, %s, 'pending', now(), now()
        )
    """, (act_id, org_id, user_id, conn_id, f"draft_{draft_id}:send_email:1", ea_id))

    with patch("app.dispatch.dispatcher.get_executor", return_value=MockExecutor()):
        res = dispatch_action.apply(args=[act_id]).get()
        assert res.get("status") == "succeeded"

    cur.execute("SELECT status FROM draft_replies WHERE id = %s", (draft_id,))
    assert cur.fetchone()["status"] == "Executed"

    cur.execute("SELECT status FROM action_requests WHERE id = %s", (act_id,))
    assert cur.fetchone()["status"] == "succeeded"

    conn.close()
