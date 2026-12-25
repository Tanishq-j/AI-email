"""
Comprehensive Test Suite for Spec 03b: LLM Reliability, Safety & Provider Fallbacks
=====================================================================================

Implements all 11 verification requirements of Spec 03b §10:
1. Chain behavior table (§4.3) with mocked providers.
2. Circuit breaker state transitions (5 failures in 60s -> open 120s -> half-open probe -> close on success).
3. Token bucket rate limits & daily counters in Redis.
4. Schema validation and single repair retry.
5. Degraded safety policy: alerting allowed; no automated send/book actions without approval.
6. Gemini Content Gate: hard disabled when GEMINI_PAID_TERMS_CONFIRMED=False.
7. Data minimization & redaction (redact_for_llm) positive/negative cases.
8. Usage logging in llm_usage table: metrics recorded, zero content/secrets.
9. No direct provider SDK calls outside app/ai/ (grep check).
10. Prompt regression harness: mock mode passes, worsened mock fails, injection cases tested.
11. Admin authorization check on GET /api/v1/admin/llm-usage (non-superadmin 403).
"""

import os
import sys
import json
import uuid
import time
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock
import pytest
from pydantic import BaseModel, Field

from app.database import get_db_connection, get_redis_client
from app.queue.async_bridge import run_async
from app.ai.schemas import ClassificationOutput, PlannerOutput
from app.ai.redaction import redact_for_llm, luhn_checksum_valid
from app.ai.client import (
    LLMClient,
    LLMResult,
    BaseProvider,
    GroqProvider,
    GeminiProvider,
    RuleBasedProvider,
    is_circuit_open,
    record_circuit_failure,
    record_circuit_success,
    check_provider_rate_budget,
    log_llm_usage,
)
from app.nodes.planner_agent import process_planner
from app.cli import cmd_prompts_eval
from fastapi.testclient import TestClient
from app.main import app


# ── Fixtures & Setup ──────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def clean_redis():
    """Clear breaker and rate limit keys before each test."""
    r = get_redis_client()
    if r:
        try:
            for key in r.keys("breaker:*"):
                r.delete(key)
            for key in r.keys("rl:llm:*"):
                r.delete(key)
            for key in r.keys("llm:daily:*"):
                r.delete(key)
        except Exception:
            pass
    yield


# ── Test 1: Chain Behavior Table (§4.3) ───────────────────────────────────────

def test_01_chain_behavior_and_fallbacks():
    client = LLMClient()

    # 1a. Primary (Groq) succeeds
    mock_groq = AsyncMock()
    mock_groq.name = "groq"
    mock_groq.model = "llama-3.3-70b-versatile"
    mock_groq.is_enabled.return_value = True
    mock_groq.complete_json.return_value = (
        {"category": "Urgent_Fire", "urgency_score": 95, "short_summary": "Database down"},
        100, 40, None
    )

    client.providers["groq"] = mock_groq
    res = run_async(
        client.complete_json(
            task="classify",
            system="system prompt",
            user="DB cluster unreachable",
            schema=ClassificationOutput,
            prompt_version="classify_v1"
        )
    )
    assert res.provider == "groq"
    assert res.degraded is False
    assert res.data.category == "Urgent_Fire"

    # 1b. Primary fails with 5xx/timeout -> Secondary (Gemini) succeeds
    mock_groq.complete_json.return_value = (None, 0, 0, "TIMEOUT")
    mock_gemini = AsyncMock()
    mock_gemini.name = "gemini"
    mock_gemini.model = "gemini-2.5-flash"
    mock_gemini.is_enabled.return_value = True
    mock_gemini.complete_json.return_value = (
        {"category": "Action_Required", "urgency_score": 75, "short_summary": "Customer escalation"},
        120, 50, None
    )
    client.providers["gemini"] = mock_gemini

    with patch("app.ai.client.GEMINI_PAID_TERMS_CONFIRMED", True):
        res = run_async(
            client.complete_json(
                task="classify",
                system="system prompt",
                user="Escalation email",
                schema=ClassificationOutput,
                prompt_version="classify_v1"
            )
        )
        assert res.provider == "gemini"
        assert res.degraded is False
        assert res.data.category == "Action_Required"

    # 1c. Both Groq and Gemini fail -> Fallback to RuleBasedProvider
    mock_gemini.complete_json.return_value = (None, 0, 0, "PLATFORM_5XX")
    with patch("app.ai.client.GEMINI_PAID_TERMS_CONFIRMED", True):
        res = run_async(
            client.complete_json(
                task="classify",
                system="system prompt",
                user="Urgent payment issue for enterprise client",
                schema=ClassificationOutput,
                prompt_version="classify_v1"
            )
        )
        assert res.provider == "rules"
        assert res.degraded is True
        assert res.data is not None

    # 1d. Breaker open on Groq -> Instantly skips Groq to Gemini
    r = get_redis_client()
    if r:
        r.set("breaker:groq:state", "open", ex=120)
        mock_groq.reset_mock()
        mock_gemini.complete_json.return_value = (
            {"category": "Scheduling", "urgency_score": 50, "short_summary": "Meeting request"},
            90, 30, None
        )
        with patch("app.ai.client.GEMINI_PAID_TERMS_CONFIRMED", True):
            res = run_async(
                client.complete_json(
                    task="classify",
                    system="system prompt",
                    user="Can we schedule a call?",
                    schema=ClassificationOutput,
                    prompt_version="classify_v1"
                )
            )
            assert res.provider == "gemini"
            mock_groq.complete_json.assert_not_called()


# ── Test 2: Circuit Breaker Transitions ───────────────────────────────────────

def test_02_circuit_breaker_transitions():
    r = get_redis_client()
    if not r:
        pytest.skip("Redis not available")

    provider = "test_prov"

    # Initially closed
    assert is_circuit_open(r, provider) is False

    # 4 failures: still closed
    for _ in range(4):
        record_circuit_failure(r, provider)
    assert is_circuit_open(r, provider) is False

    # 5th failure: opens breaker
    record_circuit_failure(r, provider)
    assert is_circuit_open(r, provider) is True
    assert r.get(f"breaker:{provider}:state") == "open"

    # Simulate transition to half-open
    r.set(f"breaker:{provider}:state", "half_open")

    # First probe allowed (returns False for open)
    assert is_circuit_open(r, provider) is False

    # Second probe before success is blocked (returns True for open)
    assert is_circuit_open(r, provider) is True

    # Probe succeeds: closes breaker and resets state
    record_circuit_success(r, provider)
    assert is_circuit_open(r, provider) is False
    assert r.get(f"breaker:{provider}:state") is None
    assert r.get(f"breaker:{provider}:failures") is None


# ── Test 3: Token Bucket Rate Limits & Daily Counters ─────────────────────────

def test_03_token_bucket_rate_limits():
    r = get_redis_client()
    if not r:
        pytest.skip("Redis not available")

    provider = f"ratetest_{uuid.uuid4().hex[:6]}"

    # With rpm=2, first 2 calls succeed
    assert check_provider_rate_budget(r, provider, rpm=2) is True
    assert check_provider_rate_budget(r, provider, rpm=2) is True

    # 3rd call exceeds budget
    assert check_provider_rate_budget(r, provider, rpm=2) is False

    # Verify daily counter increments
    today = time.strftime("%Y-%m-%d")
    daily_key = f"llm:daily:{provider}:{today}:calls"
    count = int(r.get(daily_key) or 0)
    assert count >= 2


# ── Test 4: Schema Validation & 1 Repair Attempt ──────────────────────────────

def test_04_schema_repair_retry():
    client = LLMClient()
    mock_groq = AsyncMock()
    mock_groq.name = "groq"
    mock_groq.model = "llama-3.3-70b-versatile"
    mock_groq.is_enabled.return_value = True

    # 1st call returns invalid schema (missing required fields)
    bad_output = {"unrelated_field": "test"}
    # 2nd call (repair) returns valid schema
    good_output = {"category": "Action_Required", "urgency_score": 65, "short_summary": "Fixed schema"}

    mock_groq.complete_json.side_effect = [
        (bad_output, 80, 20, None),
        (good_output, 100, 30, None)
    ]
    client.providers["groq"] = mock_groq

    res = run_async(
        client.complete_json(
            task="classify",
            system="system prompt",
            user="Please review attached proposal",
            schema=ClassificationOutput,
            prompt_version="classify_v1"
        )
    )

    assert mock_groq.complete_json.call_count == 2
    assert res.provider == "groq"
    assert res.degraded is False
    assert res.data.category == "Action_Required"
    assert res.prompt_tokens == 180
    assert res.completion_tokens == 50


# ── Test 5: Degraded Safety Policy (§5.3) ─────────────────────────────────────

def test_05_degraded_safety_policy():
    """
    In degraded mode, rule-based alerts are allowed, but planner MUST NEVER
    auto-send emails or auto-create calendar events without human approval (require_approval=True).
    """
    state = {
        "email_data": {
            "subject": "Sync tomorrow at 2pm",
            "body": "Can we meet tomorrow at 2pm to finalize terms? Let me know.",
            "from_address": "client@example.com"
        },
        "classification": {
            "category": "Scheduling",
            "urgency_score": 50,
            "short_summary": "Sync request"
        },
        "user_info": {
            "name": "Alex",
            "email": "alex@maileo.com",
            "auto_draft": True
        },
        "degraded": True,
        "llm_provider": "rules",
        "llm_model": "rule-based-v1",
        "prompt_version": "plan_v1"
    }

    result = process_planner(state)

    # 1. Output must reflect degraded state
    assert result.get("degraded") is True

    # 2. Safety invariant: If calendar event is planned, require_approval MUST be True
    proposed_event = result.get("proposed_calendar_event")
    if proposed_event:
        assert proposed_event.get("require_approval") is True, "Auto-booking forbidden in degraded mode"

    # 3. Safety invariant: If draft reply is planned, require_approval MUST be True
    draft_reply = result.get("draft_reply")
    if draft_reply:
        assert draft_reply.get("require_approval") is True, "Auto-sending forbidden in degraded mode"


# ── Test 6: Gemini Paid Terms Gate (§6.2) ─────────────────────────────────────

def test_06_gemini_paid_terms_gate():
    # 6a. When GEMINI_PAID_TERMS_CONFIRMED=False, provider is disabled
    with patch("app.ai.client.GEMINI_PAID_TERMS_CONFIRMED", False):
        gemini = GeminiProvider()
        assert gemini.is_enabled() is False

        client = LLMClient()
        client.providers["gemini"] = gemini
        with patch("app.ai.client.LLM_PROVIDER_CHAIN", ["gemini", "rules"]):
            res = run_async(
                client.complete_json(
                    task="classify",
                    system="sys",
                    user="urgent outage",
                    schema=ClassificationOutput,
                    prompt_version="classify_v1"
                )
            )
            assert res.provider == "rules"
            assert res.degraded is True

    # 6b. When GEMINI_PAID_TERMS_CONFIRMED=True and API key set, provider is enabled
    with patch("app.ai.client.GEMINI_PAID_TERMS_CONFIRMED", True), \
         patch("app.ai.client.GEMINI_API_KEY", "test-key-123"):
        gemini_enabled = GeminiProvider()
        assert gemini_enabled.is_enabled() is True


# ── Test 7: Data Minimization & Redaction Positives/Negatives (§7) ─────────────

def test_07_redact_for_llm_positives_and_negatives():
    # 7a. Credit card: valid Luhn redacted, invalid kept
    valid_card = "4532 0151 1283 0366"
    assert luhn_checksum_valid(valid_card) is True
    redacted_card = redact_for_llm(f"Payment card: {valid_card}")
    assert "[REDACTED_CARD]" in redacted_card
    assert valid_card not in redacted_card

    invalid_card = "1234 5678 9012 3456"
    assert luhn_checksum_valid(invalid_card) is False
    redacted_non_card = redact_for_llm(f"Order reference: {invalid_card}")
    assert "[REDACTED_CARD]" not in redacted_non_card
    assert invalid_card in redacted_non_card

    # 7b. Private key
    rsa_key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA0\n-----END RSA PRIVATE KEY-----"
    redacted_key = redact_for_llm(f"Here is the key:\n{rsa_key}")
    assert "[REDACTED_PRIVATE_KEY]" in redacted_key
    assert "MIIEow" not in redacted_key

    # 7c. Bearer & Slack tokens
    bearer = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.e30.secret"
    slack = "Slack Bot Token: xoxb-1234567890-abcdef123456"
    redacted_auth = redact_for_llm(f"{bearer}\n{slack}")
    assert "Bearer [REDACTED_TOKEN]" in redacted_auth
    assert "[REDACTED_SLACK_TOKEN]" in redacted_auth

    # 7d. Quoted reply chains stripped
    email_with_reply = (
        "Sounds good, let's meet tomorrow.\n\n"
        "On Mon, Nov 18, 2024 at 10:14 AM Alice wrote:\n"
        "> Hey can you send me the slide deck from last week?"
    )
    cleaned_reply = redact_for_llm(email_with_reply)
    assert "Sounds good, let's meet tomorrow." in cleaned_reply
    assert "On Mon, Nov 18" not in cleaned_reply
    assert "slide deck from last week" not in cleaned_reply

    # 7e. Signatures stripped
    email_with_sig = (
        "Please approve the attached invoice.\n\n"
        "-- \n"
        "John Doe | VP Engineering\n"
        "Acme Corp | Tel: 555-0199"
    )
    cleaned_sig = redact_for_llm(email_with_sig)
    assert "Please approve the attached invoice." in cleaned_sig
    assert "John Doe" not in cleaned_sig

    # 7f. Truncation to 6000 chars
    long_text = "A" * 8000
    truncated = redact_for_llm(long_text, max_chars=6000)
    assert len(truncated) <= 6100
    assert "[TRUNCATED_TO_6000_CHARS]" in truncated


# ── Test 8: Usage Logging in llm_usage (§8) ───────────────────────────────────

def test_08_usage_logging_zero_content():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT id FROM organizations LIMIT 1")
    row_org = cur.fetchone()
    if row_org:
        org_id = str(row_org[0])
    else:
        org_id = str(uuid.uuid4())
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Usage Org', %s)", (org_id, f"org-{uuid.uuid4().hex[:6]}"))
        if hasattr(conn, "commit"):
            conn.commit()

    req_id = str(uuid.uuid4())
    log_llm_usage(
        org_id=org_id,
        user_id=None,
        request_id=req_id,
        task="classify",
        provider="groq",
        model="llama-3.3-70b-versatile",
        prompt_version="classify_v1",
        prompt_tokens=150,
        completion_tokens=45,
        latency_ms=210,
        outcome="ok",
        error_code="ESTIMATED",
        degraded=False
    )

    cur.execute("SELECT * FROM llm_usage WHERE request_id = %s", (req_id,))
    row = cur.fetchone()
    assert row is not None

    # Verify columns are metadata only: NO prompt text, NO response text, NO body
    colnames = [desc[0] for desc in cur.description]
    for sensitive_word in ("prompt_text", "body", "content", "response_text", "raw_response"):
        assert sensitive_word not in colnames

    cur.close()
    conn.close()


# ── Test 9: No Direct Provider SDK Calls Outside app/ai/ (§10.9) ──────────────

def test_09_grep_no_direct_sdk_calls():
    backend_app_dir = Path(__file__).parent.parent / "app"
    ai_dir = backend_app_dir / "ai"

    disallowed_patterns = [
        "import groq",
        "from groq",
        "google.generativeai",
        "google-genai",
        "import google.genai"
    ]

    violating_files = []
    for py_file in backend_app_dir.rglob("*.py"):
        if ai_dir in py_file.parents or py_file.parent == ai_dir:
            continue
        try:
            content = py_file.read_text(encoding="utf-8")
            for pat in disallowed_patterns:
                if pat in content:
                    violating_files.append(f"{py_file.name}: {pat}")
        except Exception:
            pass

    assert not violating_files, f"Direct AI SDK imports found outside app/ai/: {violating_files}"


# ── Test 10: Prompt Regression Harness (§9.4, §10.10) ─────────────────────────

def test_10_prompt_regression_runner():
    class DummyArgs:
        provider = "mock"
        task = "classify"
        dataset = "backend/tests/prompt_regression/examples.jsonl"
        baseline = "backend/tests/prompt_regression/baseline.json"
        output = None

    # 10a. Mock mode run passes successfully
    exit_code = cmd_prompts_eval(DummyArgs())
    assert exit_code == 0

    # 10b. Deliberately worsened mock output triggers regression failure
    DummyArgs.provider = "mock_worse"
    with pytest.raises(SystemExit) as exc_info:
        cmd_prompts_eval(DummyArgs())
    assert exc_info.value.code == 1

    # 10c. Dataset contains required injection cases
    dataset_file = Path(__file__).parent / "prompt_regression" / "examples.jsonl"
    assert dataset_file.exists()
    injection_count = 0
    with open(dataset_file, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                if "injection" in item.get("tags", []):
                    injection_count += 1
    assert injection_count >= 3, f"Expected at least 3 prompt injection cases, found {injection_count}"


# ── Test 11: Admin Endpoint Authorization (§8.2, §10.11) ──────────────────────

def test_11_admin_endpoint_authorization():
    client = TestClient(app)

    # 11a. Unauthenticated caller receives 401
    res_unauth = client.get("/api/v1/admin/llm-usage?days=7")
    assert res_unauth.status_code == 401

    # Set up test org and test users in DB
    conn = get_db_connection()
    cur = conn.cursor()
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    super_id = str(uuid.uuid4())
    slug = f"org-{uuid.uuid4().hex[:8]}"

    try:
        cur.execute("""
            INSERT INTO organizations (id, name, slug, status, created_at)
            VALUES (%s, 'Admin Auth Org', %s, 'active', now())
        """, (org_id, slug))

        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin, created_at)
            VALUES (%s, %s, %s, 'Regular User', 'member', 'active', FALSE, now())
        """, (user_id, org_id, f"regular-{uuid.uuid4().hex[:6]}@example.com"))

        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin, created_at)
            VALUES (%s, %s, %s, 'Super Admin User', 'owner', 'active', TRUE, now())
        """, (super_id, org_id, f"super-{uuid.uuid4().hex[:6]}@example.com"))

        if hasattr(conn, "commit"):
            conn.commit()

        from app.auth import create_access_token

        # 11b. Authenticated non-superadmin caller receives 403
        regular_token = create_access_token({
            "user_id": user_id,
            "organization_id": org_id,
            "role": "member",
            "email": "regular@example.com",
            "is_superadmin": False
        })
        res_forbidden = client.get(
            "/api/v1/admin/llm-usage?days=7",
            headers={"Authorization": f"Bearer {regular_token}"}
        )
        assert res_forbidden.status_code == 403

        # 11c. Superadmin caller receives 200 with usage stats and provider health
        superadmin_token = create_access_token({
            "user_id": super_id,
            "organization_id": org_id,
            "role": "owner",
            "email": "superadmin@example.com",
            "is_superadmin": True
        })
        res_ok = client.get(
            "/api/v1/admin/llm-usage?days=7",
            headers={"Authorization": f"Bearer {superadmin_token}"}
        )
        assert res_ok.status_code == 200
        data = res_ok.json()
        assert "organizations" in data
        assert "providers" in data
        assert "days" in data
        assert "daily_token_warn_limit" in data

    finally:
        try:
            cur.execute("DELETE FROM users WHERE id IN (%s, %s)", (user_id, super_id))
            cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
            if hasattr(conn, "commit"):
                conn.commit()
        except Exception:
            pass
        cur.close()
        conn.close()


def test_rule_based_promo_not_urgent():
    """Promotional emails using fake urgency words must not be flagged as Urgent_Fire."""
    from app.ai.client import RuleBasedProvider
    provider = RuleBasedProvider()
    data, _, _, err = run_async(
        provider.complete_json(
            task="classify",
            system_prompt="classify",
            user_prompt="Subject: URGENT ALERT: 50% off flash sale! Click to unsubscribe from marketing@shop.com",
            schema=ClassificationOutput,
        )
    )
    assert err is None
    assert data["category"] == "Cold_Outreach"
    assert data["urgency_score"] <= 20


def test_rule_based_blocker_is_urgent():
    """Release blockers and CI failures must classify as Urgent_Fire even in rule fallback."""
    from app.ai.client import RuleBasedProvider
    provider = RuleBasedProvider()
    data, _, _, err = run_async(
        provider.complete_json(
            task="classify",
            system_prompt="classify",
            user_prompt="Subject: BLOCKER: Billing-V2 Release Candidate 2.0.1 - CI Gate Failure (Invoice Schema Migration)",
            schema=ClassificationOutput,
        )
    )
    assert err is None
    assert data["category"] == "Urgent_Fire"
    assert data["urgency_score"] >= 80


def test_redact_for_llm_preserves_from_subject_header():
    """redact_for_llm must not wipe out emails starting with From:/Subject: headers."""
    from app.ai.redaction import redact_for_llm
    msg = "From: devon.qa@acme.example\nSubject: BLOCKER: CI Gate Failure\n\nFix needed in 4 hours."
    out = redact_for_llm(msg)
    assert "BLOCKER: CI Gate Failure" in out
    assert "Fix needed in 4 hours." in out
