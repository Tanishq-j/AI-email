"""Phase 5 API & Cross-Tenant RLS Isolation Tests for Projects, Tasks & Schedule."""

import uuid

from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.database import get_system_connection
from app.main import app


def _setup_two_orgs():
    org_a, org_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_a, user_b = str(uuid.uuid4()), str(uuid.uuid4())
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (%s, 'P5 Org A', %s), (%s, 'P5 Org B', %s)",
            (org_a, f"p5a-{org_a[:8]}", org_b, f"p5b-{org_b[:8]}"),
        )
        cur.execute(
            "INSERT INTO users (id, organization_id, email, role, status) VALUES "
            "(%s, %s, %s, 'admin', 'active'), (%s, %s, %s, 'admin', 'active')",
            (user_a, org_a, f"p5a-{user_a[:8]}@example.com", user_b, org_b, f"p5b-{user_b[:8]}@example.com"),
        )
        conn.commit()
    finally:
        conn.close()
    return org_a, org_b, user_a, user_b


def _teardown(*org_ids: str):
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        for oid in org_ids:
            cur.execute("DELETE FROM projects WHERE organization_id = %s", (oid,))
            cur.execute("DELETE FROM users WHERE organization_id = %s", (oid,))
            cur.execute("DELETE FROM organizations WHERE id = %s", (oid,))
        conn.commit()
    finally:
        conn.close()


def test_phase5_projects_tasks_schedule_api_and_rls():
    org_a, org_b, user_a, user_b = _setup_two_orgs()
    try:
        # Seed a task + schedule item + source link in Org A
        app.dependency_overrides[get_current_user] = lambda: {
            "id": user_a, "organization_id": org_a, "role": "admin", "is_superadmin": False
        }
        client = TestClient(app)

        create_res = client.post("/api/v1/projects", json={"name": "Org A Launch", "description": "Secret launch"})
        assert create_res.status_code == 201
        proj_a = create_res.json()["id"]

        task_id = str(uuid.uuid4())
        sched_id = str(uuid.uuid4())
        conn = get_system_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO tasks (id, organization_id, project_id, title, status, source_type, source_reference) "
                "VALUES (%s, %s, %s, 'Verify SSL', 'todo', 'email', '{\"subject\":\"SSL\"}'::jsonb)",
                (task_id, org_a, proj_a),
            )
            cur.execute(
                "INSERT INTO schedule_items (id, organization_id, project_id, task_id, title, scheduled_for, duration_minutes) "
                "VALUES (%s, %s, %s, %s, 'SSL Sync', now() + interval '1 day', 30)",
                (sched_id, org_a, proj_a, task_id),
            )
            cur.execute(
                "INSERT INTO project_source_links (organization_id, project_id, source_type, source_reference, mapping_confidence) "
                "VALUES (%s, %s, 'email', '{\"subject\":\"SSL\"}'::jsonb, 0.95)",
                (org_a, proj_a),
            )
            conn.commit()
        finally:
            conn.close()

        # Org A can list, filter, inspect detail, and update task status
        assert len(client.get("/api/v1/projects", params={"q": "Launch"}).json()["projects"]) == 1
        detail = client.get(f"/api/v1/projects/{proj_a}").json()
        assert len(detail["tasks"]) == 1
        assert len(detail["schedule_items"]) == 1
        assert len(detail["source_links"]) == 1

        assert len(client.get("/api/v1/tasks", params={"status": "todo"}).json()["tasks"]) == 1
        patch_res = client.patch(f"/api/v1/tasks/{task_id}", json={"status": "done"})
        assert patch_res.status_code == 200
        assert patch_res.json()["status"] == "done"
        assert len(client.get("/api/v1/schedule-items", params={"project_id": proj_a}).json()["schedule_items"]) == 1

        # Org B cannot see or mutate Org A's project, tasks, or schedule items
        app.dependency_overrides[get_current_user] = lambda: {
            "id": user_b, "organization_id": org_b, "role": "admin", "is_superadmin": False
        }
        assert client.get("/api/v1/projects").json()["projects"] == []
        assert client.get(f"/api/v1/projects/{proj_a}").status_code == 404
        assert client.get("/api/v1/tasks").json()["tasks"] == []
        assert client.patch(f"/api/v1/tasks/{task_id}", json={"status": "blocked"}).status_code == 404
        assert client.get("/api/v1/schedule-items").json()["schedule_items"] == []
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        _teardown(org_a, org_b)
