"""
Unit Tests for Spec 02 §9 & §10: Broker Core, Encryption, State Store & n8n Client
==================================================================================
"""

import os
import uuid
import json
import pytest
import asyncio
from datetime import datetime, timezone, timedelta
import httpx
import psycopg2
from psycopg2.extras import RealDictCursor

from app.broker.encryption import encrypt_token, decrypt_token
from app.broker.state_store import save_oauth_state, pop_oauth_state
from app.broker.token_broker import (
    get_valid_access_token,
    provision_connection,
    mark_needs_reconnect,
    load_connection,
    CredentialNotUsable,
    CredentialRefreshFailed,
)
from app.database import get_db_connection

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


def test_encryption_roundtrip():
    secret = "ya29.a0AfH6SMD_very_secret_oauth_access_token_12345"
    encrypted = encrypt_token(secret)
    assert encrypted is not None
    assert encrypted != secret.encode()
    assert b"secret" not in encrypted

    decrypted = decrypt_token(encrypted)
    assert decrypted == secret

    # None and empty handling
    assert encrypt_token(None) is None
    assert decrypt_token(None) is None


def test_oauth_state_store():
    state = "state_" + uuid.uuid4().hex
    data = {"user_id": str(uuid.uuid4()), "platform": "google", "pkce_verifier": "abc123xyz"}

    # Store state
    save_oauth_state(state, data, ttl_seconds=600)

    # First retrieval -> succeeds and deletes atomically
    retrieved = pop_oauth_state(state)
    assert retrieved is not None
    assert retrieved["user_id"] == data["user_id"]
    assert retrieved["platform"] == "google"

    # Second retrieval -> None (single-use guaranteed)
    assert pop_oauth_state(state) is None

    # Unknown state -> None
    assert pop_oauth_state("non_existent_state") is None


def test_get_valid_access_token_and_hard_expiry():
    async def _run():
        conn = psycopg2.connect(DATABASE_URL)
        conn.autocommit = True
        cur = conn.cursor(cursor_factory=RealDictCursor)

        org_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        conn_id = str(uuid.uuid4())
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, "Test Org", f"org-{org_id[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))

        # 1. Fresh active token
        token_secret = "fresh-access-token-999"
        expires_future = datetime.now(timezone.utc) + timedelta(hours=2)
        cur.execute("""
            INSERT INTO platform_connections (
                id, organization_id, user_id, scope, platform, external_account_id,
                capabilities, encrypted_access_token, encrypted_refresh_token,
                access_token_expires_at, consent_granted_at, status
            ) VALUES (
                %s, %s, %s, 'user', 'google', 'ext-1',
                ARRAY['gmail'], %s, %s,
                %s, now(), 'active'
            )
        """, (conn_id, org_id, user_id, encrypt_token(token_secret), encrypt_token("refresh-123"), expires_future))

        # Retrieve valid token
        tok = await get_valid_access_token(conn_id, min_ttl=300)
        assert tok == token_secret

        # 2. Hard-expiry check (e.g. Google testing mode 7-day expiry reached)
        past_expiry = datetime.now(timezone.utc) - timedelta(hours=1)
        cur.execute("UPDATE platform_connections SET refresh_token_hard_expiry_at = %s WHERE id = %s", (past_expiry, conn_id))

        with pytest.raises(CredentialNotUsable) as exc_info:
            await get_valid_access_token(conn_id)
        assert exc_info.value.status == "needs_reconnect"

        # Confirm status in DB transitioned to needs_reconnect
        cur.execute("SELECT status, status_detail FROM platform_connections WHERE id = %s", (conn_id,))
        row = cur.fetchone()
        assert row["status"] == "needs_reconnect"
        assert row["status_detail"] == "provider_hard_expiry"

        # Clean up
        cur.execute("DELETE FROM platform_connections WHERE id = %s", (conn_id,))
        cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
        cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
        conn.close()

    asyncio.run(_run())


def test_slack_non_expiring_token():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, "Slack Org", f"org-{org_id[:8]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))

    bot_token = "xoxb-test-bot-token-slack"
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            capabilities, encrypted_access_token, encrypted_refresh_token,
            access_token_expires_at, consent_granted_at, status
        ) VALUES (
            %s, %s, %s, 'user', 'slack', 'T12345',
            ARRAY['slack'], %s, NULL,
            NULL, now(), 'active'
        )
    """, (conn_id, org_id, user_id, encrypt_token(bot_token)))

    async def _run():
        tok = await get_valid_access_token(conn_id)
        assert tok == bot_token

    asyncio.run(_run())

    # Clean up
    cur.execute("DELETE FROM platform_connections WHERE id = %s", (conn_id,))
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
    cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
    conn.close()


def test_atlassian_rotating_refresh_token(monkeypatch):
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, "Jira Org", f"org-{org_id[:8]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))

    # Initial expired token
    old_access = "old-jira-access"
    old_refresh = "old-jira-refresh"
    past_expiry = datetime.now(timezone.utc) - timedelta(minutes=10)
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            capabilities, encrypted_access_token, encrypted_refresh_token,
            access_token_expires_at, consent_granted_at, status
        ) VALUES (
            %s, %s, %s, 'user', 'jira', 'jira-acc-1',
            ARRAY['jira'], %s, %s,
            %s, now(), 'active'
        )
    """, (conn_id, org_id, user_id, encrypt_token(old_access), encrypt_token(old_refresh), past_expiry))

    new_access = "new-jira-access-777"
    new_refresh = "new-jira-rotated-refresh-888"

    # Mock refresh_atlassian_tokens
    import app.broker.token_broker as tb
    refresh_call_count = 0

    async def mock_refresh(ref_tok):
        nonlocal refresh_call_count
        refresh_call_count += 1
        assert ref_tok == old_refresh
        return {
            "access_token": new_access,
            "expires_in": 3600,
            "refresh_token": new_refresh
        }

    monkeypatch.setattr(tb, "refresh_atlassian_tokens", mock_refresh)

    async def _run():
        tok = await get_valid_access_token(conn_id)
        assert tok == new_access
        assert refresh_call_count == 1

        # Verify DB has atomically updated BOTH access and rotated refresh token
        c = load_connection(conn_id)
        assert decrypt_token(c["encrypted_access_token"]) == new_access
        assert decrypt_token(c["encrypted_refresh_token"]) == new_refresh

    asyncio.run(_run())

    # Clean up
    cur.execute("DELETE FROM platform_connections WHERE id = %s", (conn_id,))
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
    cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
    conn.close()


def test_concurrent_refresh_causes_single_refresh(monkeypatch):
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, "Google Org", f"org-{org_id[:8]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))

    # Initial expired token
    past_expiry = datetime.now(timezone.utc) - timedelta(minutes=10)
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            capabilities, encrypted_access_token, encrypted_refresh_token,
            access_token_expires_at, consent_granted_at, status
        ) VALUES (
            %s, %s, %s, 'user', 'google', 'google-acc-1',
            ARRAY['gmail'], %s, %s,
            %s, now(), 'active'
        )
    """, (conn_id, org_id, user_id, encrypt_token("old-google-access"), encrypt_token("google-refresh"), past_expiry))

    import app.broker.token_broker as tb
    refresh_counter = 0

    async def mock_refresh_google(ref_tok):
        nonlocal refresh_counter
        refresh_counter += 1
        await asyncio.sleep(0.05)  # simulate network delay
        return {
            "access_token": f"refreshed-token-{refresh_counter}",
            "expires_in": 3600
        }

    monkeypatch.setattr(tb, "refresh_google_tokens", mock_refresh_google)

    async def _run():
        # Spawn 5 concurrent callers requesting access token simultaneously
        tasks = [get_valid_access_token(conn_id) for _ in range(5)]
        results = await asyncio.gather(*tasks)

        # All callers should get the same valid refreshed token
        assert len(results) == 5
        assert all(r == "refreshed-token-1" for r in results)
        # Provider refresh was called EXACTLY ONCE
        assert refresh_counter == 1

    asyncio.run(_run())

    # Clean up
    cur.execute("DELETE FROM platform_connections WHERE id = %s", (conn_id,))
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
    cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
    conn.close()
