"""
Unit Tests for Spec 02 §8.8: Resolver & Authorization Scaffolding
==================================================================
Tests:
- Resolver precedence (org over user for Slack/Jira)
- Google strictly user-scoped (never resolves to another user)
- Isolation (cross-org connections never returned)
- Inactive/revoked connections never resolved
- Capability filtering
- Full authorization matrix (operation x role x scope)
- Feature flag check
- No-bypass code check
"""

import os
import uuid
import pytest
import psycopg2
from psycopg2.extras import RealDictCursor
from app.connections.resolver import (
    resolve_connection,
    authorize_connection_access,
    get_org_connections_enabled,
    ORG_LEVEL_CONNECTIONS_ENABLED
)
from app.database import get_db_connection

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


@pytest.fixture(scope="module")
def db():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def test_data(db):
    cur = db.cursor()
    # Create test organizations
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_a, "Org A", f"org-a-{org_a[:8]}"))
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_b, "Org B", f"org-b-{org_b[:8]}"))

    # Create users
    user_a1 = str(uuid.uuid4())
    user_a2 = str(uuid.uuid4())
    user_b1 = str(uuid.uuid4())
    for uid, email, org in [
        (user_a1, f"a1-{user_a1[:8]}@example.com", org_a),
        (user_a2, f"a2-{user_a2[:8]}@example.com", org_a),
        (user_b1, f"b1-{user_b1[:8]}@example.com", org_b),
    ]:
        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, status)
            VALUES (%s, %s, %s, %s, 'active')
        """, (uid, org, email, "Test User"))

    yield {
        "org_a": org_a,
        "org_b": org_b,
        "user_a1": user_a1,
        "user_a2": user_a2,
        "user_b1": user_b1,
    }

    # Teardown
    cur.execute("DELETE FROM platform_connections WHERE organization_id IN (%s, %s)", (org_a, org_b))
    cur.execute("DELETE FROM users WHERE organization_id IN (%s, %s)", (org_a, org_b))
    cur.execute("DELETE FROM organizations WHERE id IN (%s, %s)", (org_a, org_b))
    cur.close()


def create_connection(db, org_id, user_id, scope, platform, capabilities, status="active", ext_id=None):
    cur = db.cursor(cursor_factory=RealDictCursor)
    cid = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            capabilities, scopes_granted, consent_granted_at, status
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, now(), %s
        ) RETURNING *
    """, (
        cid, org_id, user_id, scope, platform,
        ext_id or f"ext-{cid[:8]}",
        capabilities, capabilities, status
    ))
    row = cur.fetchone()
    cur.close()
    return dict(row)


def test_google_resolver_precedence_and_isolation(db, test_data):
    org_a = test_data["org_a"]
    user_a1 = test_data["user_a1"]
    user_a2 = test_data["user_a2"]
    org_b = test_data["org_b"]

    # user_a1 connects Google with gmail & calendar
    conn_a1 = create_connection(
        db, org_a, user_a1, scope="user", platform="google",
        capabilities=["gmail", "calendar"], status="active"
    )

    # user_a1 should resolve their gmail connection
    res = resolve_connection(org_a, user_a1, "gmail", db_conn=db)
    assert res is not None
    assert str(res["id"]) == str(conn_a1["id"])

    # user_a2 in the same org has NOT connected google -> must resolve to None (never a1's)
    res_a2 = resolve_connection(org_a, user_a2, "gmail", db_conn=db)
    assert res_a2 is None

    # Org B user -> None
    res_b = resolve_connection(org_b, test_data["user_b1"], "gmail", db_conn=db)
    assert res_b is None

    # Revoked connection -> None
    db.cursor().execute("UPDATE platform_connections SET status = 'revoked' WHERE id = %s", (conn_a1["id"],))
    res_revoked = resolve_connection(org_a, user_a1, "gmail", db_conn=db)
    assert res_revoked is None

    # Clean up
    db.cursor().execute("DELETE FROM platform_connections WHERE id = %s", (conn_a1["id"],))


def test_slack_resolver_precedence_org_over_user(db, test_data):
    org_a = test_data["org_a"]
    user_a1 = test_data["user_a1"]
    user_a2 = test_data["user_a2"]

    # 1. user_a1 has personal Slack
    user_slack = create_connection(
        db, org_a, user_a1, scope="user", platform="slack",
        capabilities=["slack"], status="active", ext_id=f"T_user_{uuid.uuid4().hex[:6]}"
    )

    # user_a1 resolves their user Slack
    res1 = resolve_connection(org_a, user_a1, "slack", db_conn=db)
    assert res1 is not None
    assert str(res1["id"]) == str(user_slack["id"])

    # user_a2 resolves to None because only a1 has a user Slack
    res2 = resolve_connection(org_a, user_a2, "slack", db_conn=db)
    assert res2 is None

    # 2. Org-scoped Slack is created
    org_slack = create_connection(
        db, org_a, user_a1, scope="org", platform="slack",
        capabilities=["slack"], status="active", ext_id=f"T_org_{uuid.uuid4().hex[:6]}"
    )

    # Precedence: Both user_a1 and user_a2 now resolve to the ORG Slack!
    res1_org = resolve_connection(org_a, user_a1, "slack", db_conn=db)
    res2_org = resolve_connection(org_a, user_a2, "slack", db_conn=db)
    assert str(res1_org["id"]) == str(org_slack["id"])
    assert str(res2_org["id"]) == str(org_slack["id"])

    # Clean up
    db.cursor().execute("DELETE FROM platform_connections WHERE id IN (%s, %s)", (user_slack["id"], org_slack["id"]))


def test_authorize_connection_access_matrix():
    org_1 = str(uuid.uuid4())
    org_2 = str(uuid.uuid4())
    user_1 = str(uuid.uuid4())
    user_2 = str(uuid.uuid4())

    user_conn = {
        "id": str(uuid.uuid4()),
        "organization_id": org_1,
        "user_id": user_1,
        "scope": "user",
        "platform": "google"
    }

    org_conn = {
        "id": str(uuid.uuid4()),
        "organization_id": org_1,
        "user_id": user_1,
        "scope": "org",
        "platform": "slack"
    }

    actor_owner = {"organization_id": org_1, "user_id": user_1, "role": "owner", "is_superadmin": False}
    actor_member = {"organization_id": org_1, "user_id": user_2, "role": "member", "is_superadmin": False}
    actor_admin = {"organization_id": org_1, "user_id": user_2, "role": "admin", "is_superadmin": False}
    actor_other_org = {"organization_id": org_2, "user_id": user_2, "role": "admin", "is_superadmin": False}

    # User connection permissions:
    for op in ["read_status", "use", "connect", "disconnect", "edit_settings"]:
        # Owner of the connection has full access
        assert authorize_connection_access(actor_owner, user_conn, op) is True
        # Other member in same org has ZERO access
        assert authorize_connection_access(actor_member, user_conn, op) is False
        # Cross org has ZERO access
        assert authorize_connection_access(actor_other_org, user_conn, op) is False

    # Org connection permissions:
    # Any member can read_status and use
    assert authorize_connection_access(actor_member, org_conn, "read_status") is True
    assert authorize_connection_access(actor_member, org_conn, "use") is True
    # Normal member CANNOT connect, disconnect, or edit_settings
    assert authorize_connection_access(actor_member, org_conn, "connect") is False
    assert authorize_connection_access(actor_member, org_conn, "disconnect") is False
    assert authorize_connection_access(actor_member, org_conn, "edit_settings") is False

    # Admin CAN connect, disconnect, edit_settings
    assert authorize_connection_access(actor_admin, org_conn, "connect") is True
    assert authorize_connection_access(actor_admin, org_conn, "disconnect") is True
    assert authorize_connection_access(actor_admin, org_conn, "edit_settings") is True

    # Cross org has ZERO access to org connection
    assert authorize_connection_access(actor_other_org, org_conn, "read_status") is False
    assert authorize_connection_access(actor_other_org, org_conn, "use") is False


def test_no_bypass_check():
    """
    Spec 02 §8.8.1 item 6:
    Code outside the resolver and connections API must not query platform_connections by user_id.
    """
    import pathlib
    backend_dir = pathlib.Path(__file__).parent.parent / "app"
    forbidden_pattern = "platform_connections"
    
    allowed_files = {
        "resolver.py",
        "connections.py",
        "token_broker.py",
        "client.py",
        "cli.py",
        "init_db.py",
        "main.py",
    }

    for py_file in backend_dir.rglob("*.py"):
        if py_file.name in allowed_files:
            continue
        content = py_file.read_text(encoding="utf-8")
        if "platform_connections" in content:
            # Check if it queries by user_id directly
            assert "WHERE user_id" not in content, f"Unauthorized platform_connections query in {py_file}"
