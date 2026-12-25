"""
Integration and Unit Tests for Spec 02 §8, §14: Connections Router & Isolation
==============================================================================
"""

import os
import uuid
import json
import pytest
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi.testclient import TestClient

from app.main import app
from app.auth import create_access_token
from app.broker.encryption import encrypt_token, decrypt_token
from app.broker.state_store import save_oauth_state, pop_oauth_state

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def setup_users():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_a, "Org A", f"org-a-{org_a[:8]}"))
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_b, "Org B", f"org-b-{org_b[:8]}"))

    user_a1 = str(uuid.uuid4())
    user_a2 = str(uuid.uuid4())
    user_b1 = str(uuid.uuid4())

    for uid, email, org in [
        (user_a1, f"user-a1-{user_a1[:8]}@example.com", org_a),
        (user_a2, f"user-a2-{user_a2[:8]}@example.com", org_a),
        (user_b1, f"user-b1-{user_b1[:8]}@example.com", org_b),
    ]:
        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, status)
            VALUES (%s, %s, %s, 'Test User', 'active')
        """, (uid, org, email))

    token_a1 = create_access_token({"user_id": user_a1, "organization_id": org_a, "email": f"user-a1-{user_a1[:8]}@example.com"})
    token_a2 = create_access_token({"user_id": user_a2, "organization_id": org_a, "email": f"user-a2-{user_a2[:8]}@example.com"})
    token_b1 = create_access_token({"user_id": user_b1, "organization_id": org_b, "email": f"user-b1-{user_b1[:8]}@example.com"})

    yield {
        "org_a": org_a,
        "org_b": org_b,
        "user_a1": user_a1,
        "user_a2": user_a2,
        "user_b1": user_b1,
        "token_a1": token_a1,
        "token_a2": token_a2,
        "token_b1": token_b1,
    }

    # Teardown
    cur.execute("DELETE FROM action_requests WHERE organization_id IN (%s, %s)", (org_a, org_b))
    cur.execute("DELETE FROM platform_connections WHERE organization_id IN (%s, %s)", (org_a, org_b))
    cur.execute("DELETE FROM users WHERE organization_id IN (%s, %s)", (org_a, org_b))
    cur.execute("DELETE FROM organizations WHERE id IN (%s, %s)", (org_a, org_b))
    conn.close()


def test_authorize_url_generation_and_rejection_of_org_scope(client, setup_users):
    token = setup_users["token_a1"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Google authorize
    res_google = client.post("/api/v1/connections/google/authorize", json={"scope": "user"}, headers=headers)
    assert res_google.status_code == 200
    auth_url = res_google.json()["authorize_url"]
    assert "https://accounts.google.com/o/oauth2/v2/auth" in auth_url
    assert "code_challenge=" in auth_url
    assert "code_challenge_method=S256" in auth_url
    assert "access_type=offline" in auth_url

    # 2. Slack authorize
    res_slack = client.post("/api/v1/connections/slack/authorize", json={"scope": "user"}, headers=headers)
    assert res_slack.status_code == 200
    assert "https://slack.com/oauth/v2/authorize" in res_slack.json()["authorize_url"]

    # 3. Jira authorize
    res_jira = client.post("/api/v1/connections/jira/authorize", json={"scope": "user"}, headers=headers)
    assert res_jira.status_code == 200
    assert "https://auth.atlassian.com/authorize" in res_jira.json()["authorize_url"]

    # 4. Reject scope='org' when flag is false
    res_org = client.post("/api/v1/connections/slack/authorize", json={"scope": "org"}, headers=headers)
    assert res_org.status_code == 422
    assert "ORG_SCOPE_NOT_ENABLED" in res_org.json()["detail"]


def test_list_connections_never_returns_tokens(client, setup_users):
    user_a1 = setup_users["user_a1"]
    org_a = setup_users["org_a"]
    token_a1 = setup_users["token_a1"]

    # Create dummy connection in DB
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor()
    conn_id = str(uuid.uuid4())
    secret_tok = "super-secret-plaintext-token"
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            external_account_label, capabilities, encrypted_access_token,
            status, consent_granted_at
        ) VALUES (
            %s, %s, %s, 'user', 'google', 'sub-123',
            'user@example.com', ARRAY['gmail', 'calendar'], %s,
            'active', now()
        )
    """, (conn_id, org_a, user_a1, encrypt_token(secret_tok)))
    conn.close()

    res = client.get("/api/v1/connections", headers={"Authorization": f"Bearer {token_a1}"})
    assert res.status_code == 200
    conns = res.json()
    assert len(conns) >= 1
    c = next(x for x in conns if x["id"] == conn_id)

    # Security verification: tokens must NEVER be returned in response!
    assert "encrypted_access_token" not in c
    assert "encrypted_refresh_token" not in c
    assert "access_token" not in c
    assert secret_tok not in json.dumps(conns)

    assert c["external_account_label"] == "user@example.com"
    assert c["status"] == "active"
    assert "gmail" in c["capabilities"]


def test_isolation_cross_user_and_cross_org_returns_404(client, setup_users):
    user_a1 = setup_users["user_a1"]
    org_a = setup_users["org_a"]
    token_a1 = setup_users["token_a1"]
    token_a2 = setup_users["token_a2"]  # Same org, different user
    token_b1 = setup_users["token_b1"]  # Different org

    # Connection owned by user_a1
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor()
    conn_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            capabilities, status, consent_granted_at
        ) VALUES (
            %s, %s, %s, 'user', 'slack', 'team-iso',
            ARRAY['slack'], 'active', now()
        )
    """, (conn_id, org_a, user_a1))
    conn.close()

    # 1. user_a2 (same org, not owner) -> MUST get 404 (not 403, per Spec 02 §14)
    res_a2_disconnect = client.post(f"/api/v1/connections/{conn_id}/disconnect", headers={"Authorization": f"Bearer {token_a2}"})
    assert res_a2_disconnect.status_code == 404

    res_a2_settings = client.put(f"/api/v1/connections/{conn_id}/settings", json={"settings": {}}, headers={"Authorization": f"Bearer {token_a2}"})
    assert res_a2_settings.status_code == 404

    # 2. user_b1 (different org) -> MUST get 404
    res_b1_disconnect = client.post(f"/api/v1/connections/{conn_id}/disconnect", headers={"Authorization": f"Bearer {token_b1}"})
    assert res_b1_disconnect.status_code == 404

    # 3. user_a1 (owner) disconnects successfully
    res_a1_disconnect = client.post(f"/api/v1/connections/{conn_id}/disconnect", headers={"Authorization": f"Bearer {token_a1}"})
    assert res_a1_disconnect.status_code == 200
    assert res_a1_disconnect.json()["status"] == "revoked"


def test_resolve_action_unknown_outcome_and_isolation(client, setup_users):
    user_a1 = setup_users["user_a1"]
    org_a = setup_users["org_a"]
    token_a1 = setup_users["token_a1"]
    token_a2 = setup_users["token_a2"]

    # Insert an action_request in outcome_unknown
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor()
    action_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO action_requests (
            id, organization_id, user_id, capability, action, request_type,
            idempotency_key, status
        ) VALUES (
            %s, %s, %s, 'gmail', 'send_email', 'EXECUTE',
            %s, 'outcome_unknown'
        )
    """, (action_id, org_a, user_a1, f"key-{action_id[:8]}"))
    conn.close()

    # user_a2 cannot resolve user_a1's action -> 404
    res_a2 = client.post(
        f"/api/v1/actions/{action_id}/resolve",
        json={"resolution": "mark_succeeded"},
        headers={"Authorization": f"Bearer {token_a2}"}
    )
    assert res_a2.status_code == 404

    # user_a1 can resolve
    res_a1 = client.post(
        f"/api/v1/actions/{action_id}/resolve",
        json={"resolution": "mark_succeeded"},
        headers={"Authorization": f"Bearer {token_a1}"}
    )
    assert res_a1.status_code == 200
    assert res_a1.json()["status"] == "succeeded"
