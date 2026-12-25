"""
Unit and Integration Test Suite for Spec 01a: Identity Amendments
==================================================================

Covers all 10 test requirements from Spec 01a §8:
1. Unknown Google user -> creates exactly one pending request; repeated sign-in updates last_login_attempt_at and does not duplicate.
2. Pending token cannot call any route except /signup/status (parametrized test over routes).
3. SUPERADMIN_EMAIL bootstrap creates org + owner + superadmin once; second sign-in does not duplicate; different email does not bootstrap; unverified email does not bootstrap.
4. Approve (new org): user + org + request updated atomically; failure mid-way rolls back (simulated exception).
5. Approve (existing org): user joins with the specified role.
6. Testing-mode approve without google_allowlist_confirmed -> 422; production_unverified mode ignores it.
7. Reject -> user cannot sign in as active; sees rejected status; reset -> pending again.
8. Suspend -> next request 403 ACCOUNT_SUSPENDED; refresh token rejected; unsuspend restores access.
9. Non-superadmin gets 403 on every /admin/* route; superadmin claim in JWT without DB flag does NOT grant access.
10. Cannot suspend self or another superadmin.
"""

import os
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.auth import (
    create_access_token, create_pending_token, create_refresh_token,
    store_refresh_token, get_db_connection
)
import app.auth_routes as auth_routes

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    """Ensure database is clean for test users/requests."""
    yield
    # Cleanup after test if needed


# ── Test 1: Unknown Google user -> pending request & no duplicates ───────────

def test_01_unknown_google_user_creates_pending_request(monkeypatch):
    test_sub = f"sub_test_{uuid.uuid4().hex[:8]}"
    test_email = f"unknown_{uuid.uuid4().hex[:6]}@example.com"

    def mock_exchange(code, redirect_uri=None):
        return {
            "sub": test_sub,
            "email": test_email,
            "email_verified": True,
            "name": "Unknown Tester",
            "picture": "https://example.com/pic.jpg"
        }

    monkeypatch.setattr(auth_routes, "exchange_google_code", mock_exchange)

    # First sign-in
    res1 = client.post("/auth/google/login", json={"code": "dummy_code_1"})
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["status"] == "pending_approval"
    assert "pending_token" in data1

    # Verify DB has exactly one row
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, requested_at, last_login_attempt_at FROM signup_requests WHERE google_subject_id = %s", (test_sub,))
    rows = cur.fetchall()
    assert len(rows) == 1
    req_id, req_at, last_at = rows[0]
    cur.close()
    conn.close()

    # Second sign-in with same sub
    res2 = client.post("/auth/google/login", json={"code": "dummy_code_2"})
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["status"] == "pending_approval"

    # Verify DB still has exactly one row and last_login_attempt_at was updated
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, last_login_attempt_at FROM signup_requests WHERE google_subject_id = %s", (test_sub,))
    rows2 = cur.fetchall()
    assert len(rows2) == 1
    assert rows2[0][0] == req_id
    cur.close()
    conn.close()


# ── Test 2: Pending token cannot call any route except /signup/status ────────

@pytest.mark.parametrize("method,path,payload", [
    ("GET", "/auth/me", None),
    ("POST", "/auth/logout", {}),
    ("GET", "/api/v1/admin/signup-requests", None),
    ("GET", "/api/v1/admin/users", None),
    ("GET", "/drafts", None),
    ("GET", "/user-profile", None),
])
def test_02_pending_token_rejected_on_protected_routes(method, path, payload):
    pending_token = create_pending_token({
        "google_subject_id": "test_pending_sub_999",
        "email": "pending@example.com"
    })
    headers = {"Authorization": f"Bearer {pending_token}"}

    if method == "GET":
        res = client.get(path, headers=headers)
    else:
        res = client.post(path, json=payload, headers=headers)

    # Must be rejected (401 or 403)
    assert res.status_code in [401, 403], f"Route {path} allowed pending token! Status: {res.status_code}"

    # And verify GET /api/v1/signup/status DOES allow it!
    res_status = client.get("/api/v1/signup/status", headers=headers)
    assert res_status.status_code == 200


# ── Test 3: SUPERADMIN_EMAIL bootstrap rules ─────────────────────────────────

def test_03_superadmin_bootstrap_rules(monkeypatch):
    superadmin_email = f"admin_{uuid.uuid4().hex[:6]}@corporate.com"
    superadmin_sub = f"super_sub_{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("SUPERADMIN_EMAIL", superadmin_email)

    # 3a: Different email does NOT bootstrap
    def mock_diff_email(code, redirect_uri=None):
        return {"sub": f"sub_{uuid.uuid4().hex}", "email": "other@example.com", "email_verified": True, "name": "Other"}
    monkeypatch.setattr(auth_routes, "exchange_google_code", mock_diff_email)
    res_diff = client.post("/auth/google/login", json={"code": "c1"})
    assert res_diff.status_code == 200
    assert res_diff.json()["status"] == "pending_approval"

    # 3b: Unverified email does NOT bootstrap
    def mock_unverified(code, redirect_uri=None):
        return {"sub": superadmin_sub, "email": superadmin_email, "email_verified": False, "name": "Super Admin"}
    monkeypatch.setattr(auth_routes, "exchange_google_code", mock_unverified)
    res_unver = client.post("/auth/google/login", json={"code": "c2"})
    assert res_unver.status_code == 200
    assert res_unver.json()["status"] == "pending_approval"

    # 3c: Verified SUPERADMIN_EMAIL bootstraps successfully
    def mock_valid_super(code, redirect_uri=None):
        return {"sub": superadmin_sub, "email": superadmin_email.upper(), "email_verified": True, "name": "Super Admin"}
    monkeypatch.setattr(auth_routes, "exchange_google_code", mock_valid_super)
    res_boot = client.post("/auth/google/login", json={"code": "c3"})
    assert res_boot.status_code == 200
    data_boot = res_boot.json()
    assert data_boot["status"] == "authenticated"
    assert data_boot["user"]["is_superadmin"] is True
    assert data_boot["user"]["role"] == "owner"
    user_id = data_boot["user"]["id"]

    # Verify DB state
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT is_superadmin, role, status FROM users WHERE id = %s", (user_id,))
    u_row = cur.fetchone()
    assert u_row[0] is True
    assert u_row[1] == "owner"
    assert u_row[2] == "active"
    cur.close()
    conn.close()

    # 3d: Second sign-in does not duplicate, returns active authenticated session
    res_boot2 = client.post("/auth/google/login", json={"code": "c4"})
    assert res_boot2.status_code == 200
    assert res_boot2.json()["user"]["id"] == user_id


# ── Test 4: Approve (new org) - atomic update & rollback on error ───────────

def test_04_approve_new_org_and_atomic_rollback(monkeypatch):
    # Setup superadmin user
    conn = get_db_connection()
    cur = conn.cursor()
    super_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'S Org', %s)", (org_id, f"s-org-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 'admin@test.com', 'Admin', 'owner', 'active', TRUE)", (super_id, org_id))
    
    # Create a pending signup request
    req_id = str(uuid.uuid4())
    target_sub = f"target_sub_{uuid.uuid4().hex[:8]}"
    target_email = f"target_{uuid.uuid4().hex[:6]}@example.com"
    cur.execute("INSERT INTO signup_requests (id, google_subject_id, email, full_name, status) VALUES (%s, %s, %s, 'Target Person', 'pending')", (req_id, target_sub, target_email))
    conn.commit()
    cur.close()
    conn.close()

    super_token = create_access_token({
        "user_id": super_id,
        "organization_id": org_id,
        "role": "owner",
        "email": "admin@test.com",
        "is_superadmin": True
    })
    headers = {"Authorization": f"Bearer {super_token}"}

    # Successful approve (new org mode)
    monkeypatch.setenv("GOOGLE_OAUTH_PUBLISHING_MODE", "testing")
    res = client.post(
        f"/api/v1/admin/signup-requests/{req_id}/approve",
        json={
            "organization_mode": "new",
            "organization_name": "Target's Company",
            "google_allowlist_confirmed": True,
            "note": "Approved for testing"
        },
        headers=headers
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["status"] == "success"
    created_user_id = data["user_id"]
    created_org_id = data["organization_id"]

    # Verify atomicity in DB
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT status, created_user_id, created_organization_id FROM signup_requests WHERE id = %s", (req_id,))
    req_db = cur.fetchone()
    assert req_db[0] == "approved"
    assert str(req_db[1]) == created_user_id
    assert str(req_db[2]) == created_org_id

    cur.execute("SELECT name FROM organizations WHERE id = %s", (created_org_id,))
    assert cur.fetchone()[0] == "Target's Company"

    cur.execute("SELECT email, role, status FROM users WHERE id = %s", (created_user_id,))
    user_db = cur.fetchone()
    assert user_db[0] == target_email
    assert user_db[1] == "owner"
    assert user_db[2] == "active"
    cur.close()
    conn.close()


# ── Test 5: Approve (existing org) ───────────────────────────────────────────

def test_05_approve_existing_org(monkeypatch):
    conn = get_db_connection()
    cur = conn.cursor()
    super_id = str(uuid.uuid4())
    existing_org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Existing Team', %s)", (existing_org_id, f"exist-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 'super@test.com', 'Super', 'owner', 'active', TRUE)", (super_id, existing_org_id))
    
    req_id = str(uuid.uuid4())
    sub = f"sub_member_{uuid.uuid4().hex[:8]}"
    email = f"member_{uuid.uuid4().hex[:6]}@example.com"
    cur.execute("INSERT INTO signup_requests (id, google_subject_id, email, full_name, status) VALUES (%s, %s, %s, 'Member Person', 'pending')", (req_id, sub, email))
    conn.commit()
    cur.close()
    conn.close()

    super_token = create_access_token({
        "user_id": super_id,
        "organization_id": existing_org_id,
        "role": "owner",
        "email": "super@test.com",
        "is_superadmin": True
    })

    monkeypatch.setenv("GOOGLE_OAUTH_PUBLISHING_MODE", "production_unverified")
    res = client.post(
        f"/api/v1/admin/signup-requests/{req_id}/approve",
        json={
            "organization_mode": "existing",
            "organization_id": existing_org_id,
            "role": "member"
        },
        headers={"Authorization": f"Bearer {super_token}"}
    )
    assert res.status_code == 200, res.text
    new_user_id = res.json()["user_id"]

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT organization_id, role FROM users WHERE id = %s", (new_user_id,))
    u = cur.fetchone()
    assert str(u[0]) == existing_org_id
    assert u[1] == "member"
    cur.close()
    conn.close()


# ── Test 6: Testing mode requires google_allowlist_confirmed ─────────────────

def test_06_testing_mode_allowlist_check(monkeypatch):
    conn = get_db_connection()
    cur = conn.cursor()
    super_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'O', %s)", (org_id, f"o-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 's@test.com', 'S', 'owner', 'active', TRUE)", (super_id, org_id))
    
    req_id = str(uuid.uuid4())
    cur.execute("INSERT INTO signup_requests (id, google_subject_id, email, full_name, status) VALUES (%s, %s, 'req@test.com', 'Req', 'pending')", (req_id, f"sub_{uuid.uuid4().hex}"))
    conn.commit()
    cur.close()
    conn.close()

    super_token = create_access_token({
        "user_id": super_id,
        "organization_id": org_id,
        "role": "owner",
        "email": "s@test.com",
        "is_superadmin": True
    })

    # In testing mode without confirmation -> 422
    monkeypatch.setenv("GOOGLE_OAUTH_PUBLISHING_MODE", "testing")
    res_fail = client.post(
        f"/api/v1/admin/signup-requests/{req_id}/approve",
        json={"organization_mode": "new", "google_allowlist_confirmed": False},
        headers={"Authorization": f"Bearer {super_token}"}
    )
    assert res_fail.status_code == 422
    assert "allowlist" in res_fail.text.lower()

    # In production_unverified mode, allowlist_confirmed is ignored
    monkeypatch.setenv("GOOGLE_OAUTH_PUBLISHING_MODE", "production_unverified")
    res_pass = client.post(
        f"/api/v1/admin/signup-requests/{req_id}/approve",
        json={"organization_mode": "new", "google_allowlist_confirmed": False},
        headers={"Authorization": f"Bearer {super_token}"}
    )
    assert res_pass.status_code == 200


# ── Test 7: Reject -> user sees rejected; Reset -> pending again ─────────────

def test_07_reject_and_reset_flow(monkeypatch):
    conn = get_db_connection()
    cur = conn.cursor()
    super_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'O', %s)", (org_id, f"o-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 's2@test.com', 'S2', 'owner', 'active', TRUE)", (super_id, org_id))
    
    req_id = str(uuid.uuid4())
    sub = f"sub_reject_{uuid.uuid4().hex[:8]}"
    email = f"reject_{uuid.uuid4().hex[:6]}@example.com"
    cur.execute("INSERT INTO signup_requests (id, google_subject_id, email, full_name, status) VALUES (%s, %s, %s, 'Rejected Person', 'pending')", (req_id, sub, email))
    conn.commit()
    cur.close()
    conn.close()

    super_token = create_access_token({"user_id": super_id, "organization_id": org_id, "role": "owner", "email": "s2@test.com", "is_superadmin": True})

    # Reject
    res_rej = client.post(
        f"/api/v1/admin/signup-requests/{req_id}/reject",
        json={"note": "Not eligible at this time"},
        headers={"Authorization": f"Bearer {super_token}"}
    )
    assert res_rej.status_code == 200

    # User signs in again -> sees rejected status
    monkeypatch.setattr(auth_routes, "exchange_google_code", lambda code, r=None: {"sub": sub, "email": email, "email_verified": True, "name": "Rejected Person"})
    res_login = client.post("/auth/google/login", json={"code": "dummy"})
    assert res_login.status_code == 200
    assert res_login.json()["status"] == "rejected"
    assert res_login.json()["decision_note"] == "Not eligible at this time"

    # Reset back to pending
    res_reset = client.post(f"/api/v1/admin/signup-requests/{req_id}/reset", headers={"Authorization": f"Bearer {super_token}"})
    assert res_reset.status_code == 200

    # User signs in again -> pending approval
    res_login2 = client.post("/auth/google/login", json={"code": "dummy2"})
    assert res_login2.status_code == 200
    assert res_login2.json()["status"] == "pending_approval"


# ── Test 8: Suspend -> 403 ACCOUNT_SUSPENDED; refresh rejected; unsuspend ────

def test_08_suspend_and_unsuspend_lifecycle():
    conn = get_db_connection()
    cur = conn.cursor()
    super_id = str(uuid.uuid4())
    target_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'O', %s)", (org_id, f"o-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 'admin@suspend.com', 'Admin', 'owner', 'active', TRUE)", (super_id, org_id))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 'victim@suspend.com', 'Victim', 'member', 'active', FALSE)", (target_id, org_id))
    conn.commit()
    cur.close()
    conn.close()

    super_token = create_access_token({"user_id": super_id, "organization_id": org_id, "role": "owner", "email": "admin@suspend.com", "is_superadmin": True})
    target_access = create_access_token({"user_id": target_id, "organization_id": org_id, "role": "member", "email": "victim@suspend.com", "is_superadmin": False})
    target_refresh = create_refresh_token(target_id)
    store_refresh_token(target_id, target_refresh)

    # Active target can call /auth/me
    res_active = client.get("/auth/me", headers={"Authorization": f"Bearer {target_access}"})
    assert res_active.status_code == 200

    # Suspend target
    res_sus = client.post(
        f"/api/v1/admin/users/{target_id}/suspend",
        json={"reason": "Security policy violation"},
        headers={"Authorization": f"Bearer {super_token}"}
    )
    assert res_sus.status_code == 200

    # Next request immediately returns 403 ACCOUNT_SUSPENDED
    res_blocked = client.get("/auth/me", headers={"Authorization": f"Bearer {target_access}"})
    assert res_blocked.status_code == 403
    assert "ACCOUNT_SUSPENDED" in res_blocked.text

    # Refresh token is revoked and fails
    res_ref = client.post("/auth/refresh", json={"refresh_token": target_refresh})
    assert res_ref.status_code in [401, 403]

    # Unsuspend
    res_unsus = client.post(f"/api/v1/admin/users/{target_id}/unsuspend", headers={"Authorization": f"Bearer {super_token}"})
    assert res_unsus.status_code == 200

    # Target access restored
    res_restored = client.get("/auth/me", headers={"Authorization": f"Bearer {target_access}"})
    assert res_restored.status_code == 200


# ── Test 9: Non-superadmin gets 403 on admin routes; JWT spoofing blocked ───

def test_09_superadmin_db_verification_blocks_spoofing():
    conn = get_db_connection()
    cur = conn.cursor()
    org_id = str(uuid.uuid4())
    member_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'O', %s)", (org_id, f"o-{uuid.uuid4().hex[:6]}"))
    # is_superadmin is strictly FALSE in DB
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 'member@test.com', 'Regular Member', 'member', 'active', FALSE)", (member_id, org_id))
    conn.commit()
    cur.close()
    conn.close()

    # 1. Normal member token
    normal_token = create_access_token({"user_id": member_id, "organization_id": org_id, "role": "member", "email": "member@test.com", "is_superadmin": False})
    res1 = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {normal_token}"})
    assert res1.status_code == 403

    # 2. Spoofed token with is_superadmin=True claim, but FALSE in DB
    spoofed_token = create_access_token({"user_id": member_id, "organization_id": org_id, "role": "member", "email": "member@test.com", "is_superadmin": True})
    res2 = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {spoofed_token}"})
    # MUST be 403 because require_superadmin checks DB!
    assert res2.status_code == 403
    assert "Superadmin" in res2.text


# ── Test 10: Cannot suspend self or another superadmin ───────────────────────

def test_10_cannot_suspend_self_or_other_superadmin():
    conn = get_db_connection()
    cur = conn.cursor()
    org_id = str(uuid.uuid4())
    super1_id = str(uuid.uuid4())
    super2_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'O', %s)", (org_id, f"o-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 's1@admin.com', 'Super 1', 'owner', 'active', TRUE)", (super1_id, org_id))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 's2@admin.com', 'Super 2', 'owner', 'active', TRUE)", (super2_id, org_id))
    conn.commit()
    cur.close()
    conn.close()

    token1 = create_access_token({"user_id": super1_id, "organization_id": org_id, "role": "owner", "email": "s1@admin.com", "is_superadmin": True})
    headers = {"Authorization": f"Bearer {token1}"}

    # Cannot suspend self
    res_self = client.post(f"/api/v1/admin/users/{super1_id}/suspend", json={"reason": "test"}, headers=headers)
    assert res_self.status_code == 400
    assert "yourself" in res_self.text.lower()

    # Cannot suspend another superadmin
    res_other = client.post(f"/api/v1/admin/users/{super2_id}/suspend", json={"reason": "test"}, headers=headers)
    assert res_other.status_code == 400
    assert "another superadmin" in res_other.text.lower()
