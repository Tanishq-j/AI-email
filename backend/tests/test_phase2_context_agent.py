"""Phase 2 end-to-end tests for Context Agent (classifier, projects, tasks, schedule)."""

import uuid

from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.database import get_system_connection
from app.graph import graph_app
from app.main import app
from tests.fixtures.phase2_eval_dataset import EVAL_DATASET


def _create_temp_org_and_user():
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
            (org_id, "Phase2 Test Org", f"p2-{org_id[:8]}"),
        )
        cur.execute(
            "INSERT INTO users (id, organization_id, email, role, status) "
            "VALUES (%s, %s, %s, 'admin', 'active')",
            (user_id, org_id, f"p2-{user_id[:8]}@example.com"),
        )
        conn.commit()
    finally:
        conn.close()
    return org_id, user_id


def _cleanup_org(org_id: str):
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM projects WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM users WHERE organization_id = %s", (org_id,))
        cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
        conn.commit()
    finally:
        conn.close()


def test_phase2_full_eval_dataset_end_to_end():
    org_id, _ = _create_temp_org_and_user()
    try:
        correct = 0
        atlas_project_ids = set()
        phoenix_project_ids = set()

        for item in EVAL_DATASET:
            state = {
                "email_data": item,
                "user_info": {},
                "classification": None,
                "category": None,
                "urgency_score": None,
                "short_summary": None,
                "context": None,
                "command_package": None,
                "organization_id": org_id,
                "supervisor_target": "context_agent",
                "supervisor_trace": [],
            }
            res = graph_app.invoke(state)["context_agent_response"]
            if res["classification"] == item["expected"]:
                correct += 1

            if item.get("project_group") == "atlas_checkout":
                atlas_project_ids.add(res["project_id"])
            elif item.get("project_group") == "phoenix_auth":
                phoenix_project_ids.add(res["project_id"])

            if item["expected"] != "legitimate_actionable":
                assert res["project_action"] == "skipped"
                assert res["tasks_created"] == []

        accuracy = correct / len(EVAL_DATASET)
        assert accuracy >= 0.90, f"Classifier accuracy too low: {accuracy:.3f}"
        # Both ongoing projects must stay distinct and reuse their own project_id
        assert len(atlas_project_ids) == 1
        assert len(phoenix_project_ids) == 1
        assert atlas_project_ids != phoenix_project_ids

        # Verify DB state: task status updates ('done' and 'blocked') and schedule items
        conn = get_system_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM tasks WHERE organization_id = %s AND status = 'done'", (org_id,))
            assert cur.fetchone()[0] >= 1
            cur.execute("SELECT count(*) FROM tasks WHERE organization_id = %s AND status = 'blocked'", (org_id,))
            assert cur.fetchone()[0] >= 1
            cur.execute("SELECT count(*) FROM schedule_items WHERE organization_id = %s", (org_id,))
            assert cur.fetchone()[0] >= 4
            cur.execute("SELECT count(*) FROM project_source_links WHERE organization_id = %s", (org_id,))
            assert cur.fetchone()[0] == 22
        finally:
            conn.close()
    finally:
        _cleanup_org(org_id)


def test_phase2_manual_project_api_endpoints():
    org_id, user_id = _create_temp_org_and_user()
    app.dependency_overrides[get_current_user] = lambda: {
        "id": user_id,
        "organization_id": org_id,
        "role": "admin",
        "is_superadmin": False,
    }
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/projects",
            json={"name": "Manual Security Review", "description": "Quarterly review"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["creation_source"] == "manual"
        assert data["created_by"] == user_id
        proj_id = data["id"]

        list_resp = client.get("/api/v1/projects")
        assert list_resp.status_code == 200
        assert any(p["id"] == proj_id for p in list_resp.json()["projects"])

        detail_resp = client.get(f"/api/v1/projects/{proj_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["name"] == "Manual Security Review"
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        _cleanup_org(org_id)


def test_phase2_edge_cases_newsletter_natural_date_and_task_disambiguation():
    from app.agents.context_agent.classifier import classify_inbound_item
    from app.agents.context_agent.task_extractor import _parse_concrete_datetime
    from app.agents.context_agent.graph import run_context_pipeline

    # 1. Noisy newsletter without literal "unsubscribe"
    nl = classify_inbound_item({
        "sender": "digest@vendor.io",
        "subject": "Weekly Product Roundup",
        "body": "View in browser. You are receiving this email because you signed up. Manage your preferences.",
        "thread_length": 1,
        "is_reply": False,
    })
    assert nl.category == "spam_noise"

    # 2. Natural-language month-day + timezone abbreviation
    dt, dur = _parse_concrete_datetime("Let's sync on December 28, 2026 at 10:00 AM EST for 45 minutes.")
    assert dt is not None
    assert dt.year == 2026 and dt.month == 12 and dt.day == 28 and dt.hour == 15 and dt.minute == 0
    assert dur == 45

    # 3. Disambiguating task status updates across multiple open tasks in one project
    org_id, _ = _create_temp_org_and_user()
    try:
        r1 = run_context_pipeline({
            "subject": "Apollo Launch: Configure DNS records",
            "body": "Please configure DNS records for Apollo Launch.",
            "thread_id": "t-dns",
            "is_reply": False,
        }, org_id=org_id)
        r2 = run_context_pipeline({
            "subject": "Apollo Launch: Rotate TLS certificate",
            "body": "Please rotate TLS certificate for Apollo Launch.",
            "thread_id": "t-tls",
            "is_reply": False,
        }, org_id=org_id)
        assert r1["project_id"] == r2["project_id"]

        # Reply specifically about DNS (older task!) should mark DNS done, leaving TLS todo
        r3 = run_context_pipeline({
            "subject": "Re: Apollo Launch: Configure DNS records",
            "body": "Configure DNS records is done.",
            "thread_id": "t-dns",
            "is_reply": True,
        }, org_id=org_id)
        assert len(r3["tasks_updated"]) == 1
        assert "DNS" in r3["tasks_updated"][0]["title"]
        assert r3["tasks_updated"][0]["status"] == "done"
    finally:
        _cleanup_org(org_id)
