"""
Phase 6 Integration Audit Tests (Parts 1, 2.1, 2.2, 2.3)
========================================================

Tests all 5 end-to-end multi-agent scenarios, performance sanity comparison,
and sub-agent failure-injection graceful degradation.
"""

import asyncio
import http.server
import statistics
import threading
import time
import uuid
from unittest.mock import AsyncMock, patch

from app.agents.platform_agent import get_connector
from app.agents.platform_agent.guardrails import enqueue_prepared_action_for_approval
from app.agents.platform_agent.memory import query_platform_facts
from app.database import get_system_connection
from app.dispatch.executor import DirectExecutor
from app.dispatch.models import ExecutorRequest
from app.graph import graph_app


def _setup_org():
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'P6 Audit Org', %s)", (org_id, f"p6-{org_id[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, role, status) VALUES (%s, %s, %s, 'admin', 'active')", (user_id, org_id, f"p6-{user_id[:8]}@example.com"))
        cur.execute(
            "INSERT INTO platform_connections (id, organization_id, user_id, platform, scope, status, consent_granted_at) "
            "VALUES (%s, %s, %s, 'slack', 'org', 'active', now())",
            (conn_id, org_id, user_id),
        )
        conn.commit()
    finally:
        conn.close()
    return org_id, user_id, conn_id


def _teardown(org_id: str):
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM llm_usage WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM action_requests WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM platform_connections WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM projects WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM users WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
        conn.commit()
    finally:
        conn.close()


def test_phase6_five_e2e_scenarios():
    org_id, user_id, conn_id = _setup_org()
    captured = []

    class Echo(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            captured.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true, "ts": "1700000.1"}')

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Echo)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    try:
        # Scenario 1: Email creates project -> later Slack message maps to SAME project
        s1_email = graph_app.invoke({
            "email_data": {
                "sender": "maya@acme.com",
                "subject": "Atlas Checkout Migration: Stripe webhook timeout",
                "body": "Please investigate Atlas Checkout Migration Stripe webhook timeout by tomorrow.",
                "thread_id": "t-atlas-1",
            },
            "user_info": {}, "classification": None, "category": None, "urgency_score": None,
            "short_summary": None, "context": None, "command_package": None,
            "organization_id": org_id, "supervisor_target": "context_agent", "supervisor_trace": [],
        })
        proj_id = s1_email["context_agent_response"]["project_id"]
        assert s1_email["context_agent_response"]["project_action"] == "created"

        s1_slack = graph_app.invoke({
            "email_data": {}, "user_info": {}, "classification": None, "category": None, "urgency_score": None,
            "short_summary": None, "context": None, "command_package": None,
            "organization_id": org_id, "supervisor_target": "platform_to_context", "supervisor_trace": [],
            "platform_event": {
                "platform": "slack",
                "event": {"channel": "C_ATLAS", "user": "U_DEV", "ts": "10.1", "text": "Atlas Checkout Migration: please check retry queue."},
            },
        })
        assert s1_slack["context_agent_response"]["project_action"] == "matched"
        assert s1_slack["context_agent_response"]["project_id"] == proj_id

        # Scenario 2: Spam email does NOT spawn a project
        s2_spam = graph_app.invoke({
            "email_data": {
                "sender": "deals@promo.io",
                "subject": "URGENT: 50% off flash sale!",
                "body": "Act now! Unsubscribe anytime.",
                "thread_length": 1, "is_reply": False,
            },
            "user_info": {}, "classification": None, "category": None, "urgency_score": None,
            "short_summary": None, "context": None, "command_package": None,
            "organization_id": org_id, "supervisor_target": "context_agent", "supervisor_trace": [],
        })
        assert s2_spam["context_agent_response"]["classification"] == "spam_noise"
        assert s2_spam["context_agent_response"]["project_action"] == "skipped"

        # Scenario 3: Jira update marks existing task 'done' instead of creating duplicate
        s3_jira = graph_app.invoke({
            "email_data": {}, "user_info": {}, "classification": None, "category": None, "urgency_score": None,
            "short_summary": None, "context": None, "command_package": None,
            "organization_id": org_id, "supervisor_target": "platform_to_context", "supervisor_trace": [],
            "platform_event": {
                "platform": "jira",
                "issue": {
                    "key": "ATLAS-104",
                    "fields": {"project": {"key": "ATLAS"}, "summary": "Re: Atlas Checkout Migration: Stripe webhook timeout"},
                },
                "comment": {"id": "c-104", "body": "Stripe webhook timeout is done and verified in staging."},
            },
        })
        assert s3_jira["context_agent_response"]["project_id"] == proj_id
        assert len(s3_jira["context_agent_response"]["tasks_updated"]) == 1
        assert s3_jira["context_agent_response"]["tasks_updated"][0]["status"] == "done"
        assert s3_jira["context_agent_response"]["tasks_created"] == []

        # Scenario 4: Memory boundary — Platform facts in Redis hold raw metadata only
        facts = query_platform_facts(org_id, "slack", "C_ATLAS")
        assert facts is not None
        assert facts["channel_or_project"] == "C_ATLAS"
        assert "project_id" not in facts
        assert "retry queue" not in str(facts)

        # Scenario 5: Full 3-agent inbound Slack -> Main -> Approval Queue -> Post-approval dispatch
        s5 = graph_app.invoke({
            "email_data": {}, "user_info": {"name": "Operator"}, "classification": None, "category": None,
            "urgency_score": None, "short_summary": None, "context": None, "command_package": None,
            "organization_id": org_id, "supervisor_target": "full_pipeline", "supervisor_trace": [],
            "platform_event": {
                "platform": "slack",
                "event": {"channel": "C_ATLAS", "user": "U_OPS", "ts": "10.9", "text": "Can you confirm Atlas Checkout Migration status?"},
            },
        })
        assert s5["supervisor_trace"] == ["platform_agent", "context_agent"]
        assert len(captured) == 0

        conn = get_system_connection()
        try:
            q = enqueue_prepared_action_for_approval(
                conn, org_id, user_id, conn_id,
                get_connector("slack").prepare_outbound_action("post_message", {"channel": "C_ATLAS", "text": "Confirmed"}),
            )
            conn.commit()
            assert q["status"] == "pending"
        finally:
            conn.close()

        ex = DirectExecutor()
        with patch.object(ex, "_resolve_base_url", return_value=base), \
             patch("app.dispatch.executor.get_valid_access_token", new_callable=AsyncMock, return_value="tok"):
            resp = asyncio.run(ex.execute(ExecutorRequest(
                contract_version="1.1", request_id="p6-s5", organization_id=org_id,
                action="post_message", capability="slack", connection_id=conn_id,
                http=get_connector("slack").prepare_outbound_action("post_message", {"channel": "C_ATLAS", "text": "Confirmed"}).http,
            )))
            assert resp.platform_status == 200
        assert len(captured) == 1
    finally:
        srv.shutdown()
        _teardown(org_id)


def test_phase6_performance_sanity():
    from app.ai.client import LLMResult
    from app.ai.schemas import ClassificationOutput, PlannerOutput

    org_id, _, _ = _setup_org()
    try:
        single_times = []
        multi_times = []
        cls_res = LLMResult(
            data=ClassificationOutput(category="Action_Required", urgency_score=50, short_summary="Perf check"),
            provider="rules", model="perf-stub", degraded=False,
        )
        plan_res = LLMResult(
            data=PlannerOutput(action="draft_task", status="pending", suggested_draft="Ack", intelligence_reasoning="Perf"),
            provider="rules", model="perf-stub", degraded=False,
        )
        with patch("app.nodes.classifier_agent.llm_client.complete_json", new=AsyncMock(return_value=cls_res)), \
             patch("app.nodes.planner_agent.llm_client.complete_json", new=AsyncMock(return_value=plan_res)):
            for i in range(5):
                t0 = time.perf_counter()
                graph_app.invoke({
                    "email_data": {"sender": "a@b.com", "subject": f"Perf {i}", "body": "Please check."},
                    "user_info": {}, "classification": None, "category": None, "urgency_score": None,
                    "short_summary": None, "context": None, "command_package": None,
                })
                single_times.append((time.perf_counter() - t0) * 1000.0)

                t1 = time.perf_counter()
                graph_app.invoke({
                    "email_data": {}, "user_info": {}, "classification": None, "category": None,
                    "urgency_score": None, "short_summary": None, "context": None, "command_package": None,
                    "organization_id": org_id, "supervisor_target": "full_pipeline", "supervisor_trace": [],
                    "platform_event": {
                        "platform": "slack",
                        "event": {"channel": "C_PERF", "user": "U1", "ts": f"1.{i}", "text": "Atlas Perf: please check status."},
                    },
                })
                multi_times.append((time.perf_counter() - t1) * 1000.0)

        print(
            f"\nPERF_SANITY single_mean_ms={statistics.mean(single_times):.2f} "
            f"multi_mean_ms={statistics.mean(multi_times):.2f} "
            f"single_p50_ms={statistics.median(single_times):.2f} "
            f"multi_p50_ms={statistics.median(multi_times):.2f}"
        )
        assert statistics.mean(multi_times) < 2000.0
    finally:
        _teardown(org_id)


def test_phase6_failure_injection_graceful_degradation():
    org_id, _, _ = _setup_org()
    try:
        # 1. Context Agent timeout -> degrades to manual review without crashing
        with patch("app.agents.context_agent.graph.match_or_create_project", side_effect=TimeoutError("simulated timeout")):
            r_ctx = graph_app.invoke({
                "email_data": {"subject": "Urgent outage", "body": "Please investigate outage now."},
                "user_info": {}, "classification": None, "category": None, "urgency_score": None,
                "short_summary": None, "context": None, "command_package": None,
                "organization_id": org_id, "supervisor_target": "context_agent", "supervisor_trace": [],
            })
        assert r_ctx["context_agent_response"]["status"] == "degraded_manual_review"
        assert r_ctx["context_agent_response"]["requires_manual_review"] is True
        assert r_ctx["context_agent_response"]["project_action"] == "skipped"

        # 2. Platform Agent crash -> degrades to manual review with approved=False
        with patch("app.agents.platform_agent.slack.SlackConnector.ingest_event", side_effect=RuntimeError("simulated crash")):
            r_plat = graph_app.invoke({
                "email_data": {}, "user_info": {}, "classification": None, "category": None,
                "urgency_score": None, "short_summary": None, "context": None, "command_package": None,
                "organization_id": org_id, "supervisor_target": "platform_to_context", "supervisor_trace": [],
                "platform_event": {"platform": "slack", "event": {"channel": "C1", "text": "Crash"}},
            })
        assert r_plat["platform_agent_response"]["status"] == "degraded_manual_review"
        assert r_plat["platform_agent_response"]["requires_manual_review"] is True
        assert r_plat["platform_agent_response"]["approved"] is False
    finally:
        _teardown(org_id)
