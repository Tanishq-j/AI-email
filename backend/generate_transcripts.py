"""
Script to generate the 5 required endpoint transcripts for Spec 01a §10:
1. Pending signup
2. Approve
3. Sign-in after approve
4. Suspend
5. Suspended sign-in
"""

import json
import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.auth import create_access_token, get_db_connection
import app.auth_routes as auth_routes

client = TestClient(app)

def run():
    print("=" * 80)
    print("SPEC 01a ENDPOINT TRANSCRIPTS")
    print("=" * 80)

    # Setup Superadmin
    conn = get_db_connection()
    cur = conn.cursor()
    super_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Platform Admin Org', %s)", (org_id, f"admin-{uuid.uuid4().hex[:6]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status, is_superadmin) VALUES (%s, %s, 'superadmin@maileo.io', 'Super Admin', 'owner', 'active', TRUE)", (super_id, org_id))
    conn.commit()
    cur.close()
    conn.close()

    super_token = create_access_token({
        "user_id": super_id,
        "organization_id": org_id,
        "role": "owner",
        "email": "superadmin@maileo.io",
        "is_superadmin": True
    })

    test_sub = f"sub_demo_{uuid.uuid4().hex[:8]}"
    test_email = f"alice_{uuid.uuid4().hex[:6]}@example.com"
    test_name = "Alice Wonder"

    # Mock Google exchange for Alice
    def mock_alice(code, redirect_uri=None):
        return {
            "sub": test_sub,
            "email": test_email,
            "email_verified": True,
            "name": test_name,
            "picture": "https://lh3.googleusercontent.com/demo.jpg"
        }

    auth_routes.exchange_google_code = mock_alice

    # ─────────────────────────────────────────────────────────────────────────
    # 1. PENDING SIGNUP
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 1. PENDING SIGNUP REQUEST ---")
    print(f"POST /auth/google/login")
    req_body_1 = {"code": "google_auth_code_alice_123"}
    print(f"Request Body: {json.dumps(req_body_1, indent=2)}")
    res1 = client.post("/auth/google/login", json=req_body_1)
    print(f"Response Status: {res1.status_code}")
    print(f"Response Body: {json.dumps(res1.json(), indent=2)}")

    # Get request ID from DB
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id FROM signup_requests WHERE google_subject_id = %s", (test_sub,))
    signup_req_id = str(cur.fetchone()[0])
    cur.close()
    conn.close()

    # ─────────────────────────────────────────────────────────────────────────
    # 2. APPROVE
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 2. APPROVE SIGNUP REQUEST (SUPERADMIN) ---")
    print(f"POST /api/v1/admin/signup-requests/{signup_req_id}/approve")
    print(f"Authorization: Bearer <superadmin_jwt>")
    req_body_2 = {
        "organization_mode": "new",
        "organization_name": "Alice's Innovation Lab",
        "role": "owner",
        "google_allowlist_confirmed": True,
        "note": "Approved for beta trial"
    }
    print(f"Request Body: {json.dumps(req_body_2, indent=2)}")
    res2 = client.post(
        f"/api/v1/admin/signup-requests/{signup_req_id}/approve",
        json=req_body_2,
        headers={"Authorization": f"Bearer {super_token}"}
    )
    print(f"Response Status: {res2.status_code}")
    print(f"Response Body: {json.dumps(res2.json(), indent=2)}")
    approved_user_id = res2.json()["user_id"]

    # ─────────────────────────────────────────────────────────────────────────
    # 3. SIGN-IN AFTER APPROVE
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 3. SIGN-IN AFTER APPROVAL ---")
    print(f"POST /auth/google/login")
    req_body_3 = {"code": "google_auth_code_alice_post_approve"}
    print(f"Request Body: {json.dumps(req_body_3, indent=2)}")
    res3 = client.post("/auth/google/login", json=req_body_3)
    print(f"Response Status: {res3.status_code}")
    print(f"Response Body: {json.dumps(res3.json(), indent=2)}")
    alice_access_token = res3.json()["access_token"]

    # ─────────────────────────────────────────────────────────────────────────
    # 4. SUSPEND
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 4. SUSPEND USER (SUPERADMIN) ---")
    print(f"POST /api/v1/admin/users/{approved_user_id}/suspend")
    print(f"Authorization: Bearer <superadmin_jwt>")
    req_body_4 = {"reason": "Policy compliance audit required"}
    print(f"Request Body: {json.dumps(req_body_4, indent=2)}")
    res4 = client.post(
        f"/api/v1/admin/users/{approved_user_id}/suspend",
        json=req_body_4,
        headers={"Authorization": f"Bearer {super_token}"}
    )
    print(f"Response Status: {res4.status_code}")
    print(f"Response Body: {json.dumps(res4.json(), indent=2)}")

    # ─────────────────────────────────────────────────────────────────────────
    # 5. SUSPENDED SIGN-IN & ACCESS ATTEMPT
    # ─────────────────────────────────────────────────────────────────────────
    print("\n--- 5. SUSPENDED USER ACCESS & LOGIN ATTEMPTS ---")
    print("5a. Authenticated request using previous access token:")
    print("GET /auth/me")
    print("Authorization: Bearer <alice_access_token>")
    res5a = client.get("/auth/me", headers={"Authorization": f"Bearer {alice_access_token}"})
    print(f"Response Status: {res5a.status_code}")
    print(f"Response Body: {json.dumps(res5a.json(), indent=2)}")

    print("\n5b. Google sign-in attempt while suspended:")
    print("POST /auth/google/login")
    req_body_5b = {"code": "google_auth_code_alice_suspended"}
    print(f"Request Body: {json.dumps(req_body_5b, indent=2)}")
    res5b = client.post("/auth/google/login", json=req_body_5b)
    print(f"Response Status: {res5b.status_code}")
    print(f"Response Body: {json.dumps(res5b.json(), indent=2)}")

    print("\n" + "=" * 80)
    print("TRANSCRIPTS COMPLETED SUCCESSFULLY")
    print("=" * 80)

if __name__ == "__main__":
    run()
