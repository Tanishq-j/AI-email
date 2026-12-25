"""
Tests for Spec 06: Deployment, Operations, System Monitor & Preflight Checks
===========================================================================
"""

import os
import uuid
import pytest
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.auth import create_access_token
from app.database import get_system_connection
from app.routes_policy import ROUTE_POLICY, get_all_app_routes

client = TestClient(app)


@pytest.fixture
def auth_env():
    """Seeds a test organization with superadmin and member users."""
    conn = get_system_connection()
    org_id = str(uuid.uuid4())
    admin_id = str(uuid.uuid4())
    member_id = str(uuid.uuid4())
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Deploy Org', %s);", (org_id, f"dep-{org_id[:8]}"))
        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, role, is_superadmin, status, google_subject_id)
            VALUES (%s, %s, %s, 'Super Admin', 'owner', TRUE, 'active', %s);
        """, (admin_id, org_id, f"admin-{admin_id[:6]}@example.com", f"gid-{admin_id[:8]}"))
        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, role, is_superadmin, status)
            VALUES (%s, %s, %s, 'Normal Member', 'member', FALSE, 'active');
        """, (member_id, org_id, f"member-{member_id[:6]}@example.com"))
        conn.commit()

        admin_token = create_access_token({"user_id": admin_id, "sub": admin_id, "organization_id": org_id, "role": "owner", "is_superadmin": True})
        member_token = create_access_token({"user_id": member_id, "sub": member_id, "organization_id": org_id, "role": "member", "is_superadmin": False})

        return {
            "org_id": org_id,
            "admin_token": admin_token,
            "member_token": member_token,
            "admin_id": admin_id,
            "member_id": member_id
        }
    finally:
        conn.close()


def test_system_overview_superadmin_access(auth_env):
    """Superadmin receives 200 with complete host, application, and google ledger metrics."""
    res = client.get(
        "/api/v1/admin/system",
        headers={"Authorization": f"Bearer {auth_env['admin_token']}"}
    )
    assert res.status_code == 200, res.text
    data = res.json()

    # Host metrics structure
    assert "host" in data
    assert "system" in data["host"]
    assert "memory" in data["host"]["system"]
    assert "disk" in data["host"]["system"]
    assert "load" in data["host"]["system"]

    # Application health structure
    assert "application" in data
    app_data = data["application"]
    assert "queue_depths" in app_data
    assert "critical" in app_data["queue_depths"]
    assert "actions" in app_data["queue_depths"]
    assert "pipeline" in app_data["queue_depths"]
    assert "open_task_failures" in app_data
    assert "redis_memory" in app_data

    # Google 100-user ledger structure
    assert "google_ledger" in data
    ledger = data["google_ledger"]
    assert ledger["limit"] == 100
    assert ledger["warning_threshold"] == 80
    assert isinstance(ledger["connected_count"], int)
    assert ledger["connected_count"] >= 1
    assert isinstance(ledger["accounts"], list)
    assert any(a["email"].startswith("admin-") for a in ledger["accounts"])


def test_system_overview_member_forbidden(auth_env):
    """Non-superadmin member is forbidden (403) from viewing system infrastructure."""
    res = client.get(
        "/api/v1/admin/system",
        headers={"Authorization": f"Bearer {auth_env['member_token']}"}
    )
    assert res.status_code == 403


def test_system_overview_unauthenticated_rejected():
    """Unauthenticated requests are rejected (401)."""
    res = client.get("/api/v1/admin/system")
    assert res.status_code == 401


def test_guard_route_policy_covers_admin_system():
    """Verifies that the /api/v1/admin/system route is mapped in ROUTE_POLICY."""
    assert ("GET", "/api/v1/admin/system") in ROUTE_POLICY
    assert ROUTE_POLICY[("GET", "/api/v1/admin/system")] == "admin_superadmin"


def test_preflight_checks_validation():
    """Verifies that preflight functions correctly catch configuration defects."""
    try:
        from deploy.scripts.preflight import check_env_vars
    except ModuleNotFoundError:
        pytest.skip("deploy/ not mounted in container")

    # Test missing Fernet keys
    old_val = os.environ.get("TOKEN_ENCRYPTION_KEYS")
    try:
        os.environ["TOKEN_ENCRYPTION_KEYS"] = ""
        errors = check_env_vars()
        assert any("TOKEN_ENCRYPTION_KEYS is required" in e for e in errors)
    finally:
        if old_val:
            os.environ["TOKEN_ENCRYPTION_KEYS"] = old_val

    # Test short JWT secret
    old_jwt = os.environ.get("JWT_SECRET_KEY")
    try:
        os.environ["JWT_SECRET_KEY"] = "short"
        errors = check_env_vars()
        assert any("JWT_SECRET_KEY must be at least 32 characters" in e for e in errors)
    finally:
        if old_jwt:
            os.environ["JWT_SECRET_KEY"] = old_jwt


def test_deployment_artifacts_exist():
    """Verifies that all required Spec 06 deployment and documentation files exist."""
    root = Path(__file__).parent.parent.parent
    required_files = [
        root / "deploy" / "docker-compose.prod.yml",
        root / "deploy" / "Caddyfile",
        root / "deploy" / ".env.prod.example",
        root / "deploy" / "redis.conf",
        root / "deploy" / "postgres" / "init" / "01_init_roles_and_extensions.sql",
        root / "deploy" / "scripts" / "preflight.py",
        root / "deploy" / "scripts" / "deploy.sh",
        root / "deploy" / "scripts" / "rollback.sh",
        root / "deploy" / "scripts" / "backup.sh",
        root / "deploy" / "scripts" / "restore.sh",
        root / "deploy" / "scripts" / "metrics.sh",
        root / "deploy" / "scripts" / "smoke.sh",
        root / "deploy" / "scripts" / "bootstrap_vm.sh",
        root / ".github" / "workflows" / "ci.yml",
        root / ".github" / "workflows" / "deploy.yml",
        root / ".github" / "workflows" / "frontend-pages.yml",
        root / "frontend" / "public" / "_redirects",
        root / "frontend" / "public" / "_headers",
        root / "docs" / "ops" / "sizing_decision.md",
        root / "docs" / "ops" / "provider_facts.md",
        root / "docs" / "ops" / "dns_plan.md",
        root / "docs" / "ops" / "runbook.md",
        root / "docs" / "ops" / "go_live_checklist.md",
        root / "docs" / "ops" / "architecture_overview.md",
    ]

    for req_file in required_files:
        if not req_file.exists() and not Path("/deploy").exists():
            pytest.skip(f"deploy/ not mounted in container: {req_file}")
        assert req_file.exists(), f"Missing required Spec 06 artifact: {req_file}"
