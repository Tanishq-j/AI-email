"""
Test Suite for Spec 04: Unified Context Store & Retrieval
Covers:
- Text sanitization, signature stripping, secret redaction (clean_for_index)
- Deterministic chunking & hashing
- Encryption at rest for context chunks
- Semantic vector retrieval & link boosting
- Zero-leakage cross-user private Gmail isolation
- Zero-leakage cross-tenant isolation
- Webhook signature verification (Slack & Jira)
- User Gmail context settings & purge
"""
import pytest
import hmac
import hashlib
import time
import uuid
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db_connection
from app.context.chunking import clean_for_index, chunk_text, hash_content
from app.context.service import (
    index_document,
    purge_user_private_context,
    toggle_gmail_context_setting,
    get_gmail_context_setting
)
from app.context.retrieval import retrieve_context
from app.broker.encryption import decrypt_token


@pytest.fixture
def test_client():
    return TestClient(app)


def _create_test_env():
    """Helper to create a test organization, test users, and test sources."""
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    user2_id = str(uuid.uuid4())
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        # Org
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                    (org_id, f"Test Org {org_id[:6]}", f"org-{org_id[:8]}"))
        # Users
        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, role, status)
            VALUES (%s, %s, %s, 'Test User', 'member', 'active')
        """, (user_id, org_id, f"user-{user_id[:6]}@example.com"))
        cur.execute("""
            INSERT INTO users (id, organization_id, email, full_name, role, status)
            VALUES (%s, %s, %s, 'Test User 2', 'member', 'active')
        """, (user2_id, org_id, f"user2-{user2_id[:6]}@example.com"))

        # Context sources
        cur.execute("""
            INSERT INTO context_sources (organization_id, source_type, display_name, visibility, status)
            VALUES (%s, 'upload', 'Documentation Uploads', 'org', 'active')
            RETURNING id
        """, (org_id,))
        doc_src_id = str(cur.fetchone()[0])

        cur.execute("""
            INSERT INTO context_sources (organization_id, source_type, external_id, display_name, visibility, status)
            VALUES (%s, 'jira_project', 'PROJ', 'Jira PROJ Project', 'org', 'active')
            RETURNING id
        """, (org_id,))
        jira_src_id = str(cur.fetchone()[0])

        cur.execute("""
            INSERT INTO context_sources (organization_id, source_type, display_name, visibility, owner_user_id, status)
            VALUES (%s, 'gmail', 'Gmail Personal', 'private_user', %s, 'active')
            RETURNING id
        """, (org_id, user_id))
        gmail_src_id = str(cur.fetchone()[0])

        conn.commit()
        return {
            "org_id": org_id,
            "user_id": user_id,
            "user2_id": user2_id,
            "doc_src_id": doc_src_id,
            "jira_src_id": jira_src_id,
            "gmail_src_id": gmail_src_id
        }
    finally:
        conn.close()


# ── 1. Chunking and Sanitization Tests ──────────────────────────────
def test_clean_for_index_signature_and_secrets():
    raw_text = (
        "Here is the project proposal.\n\n"
        "Secret token is sk-12345678901234567890123456789012.\n"
        "Card: 4111 1111 1111 1111.\n"
        "-- \n"
        "John Doe\nVP Engineering\nAcme Corp"
    )
    cleaned = clean_for_index(raw_text)
    
    # Secrets must be redacted
    assert "sk-12345678901234567890123456789012" not in cleaned
    assert "4111 1111 1111 1111" not in cleaned
    assert "[REDACTED_API_KEY]" in cleaned
    assert "[REDACTED_CARD]" in cleaned
    
    # Signature should be stripped
    assert "VP Engineering" not in cleaned


def test_chunk_text_deterministic():
    text = "Short paragraph 1. " * 50
    chunks = chunk_text(text, target_chars=200, overlap_chars=40)
    assert len(chunks) > 0
    # Determinism
    chunks2 = chunk_text(text, target_chars=200, overlap_chars=40)
    assert chunks == chunks2


# ── 2. Encryption at Rest & Ingestion ───────────────────────────────
def test_index_document_encryption_at_rest():
    env = _create_test_env()
    content = "Confidential architectural decision for project Alpha."

    doc_id = index_document(
        org_id=env["org_id"],
        source_id=env["doc_src_id"],
        source_type="upload",
        kind="upload",
        external_id=str(uuid.uuid4()),
        title="Architecture Decision",
        content=content,
        visibility="org"
    )
    assert doc_id is not None

    # Verify chunks are stored encrypted in the database
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT content_enc FROM context_chunks WHERE document_id = %s", (doc_id,))
            rows = cur.fetchall()
            assert len(rows) > 0
            for row in rows:
                enc = row[0]
                assert content not in enc  # Plaintext is not stored directly
                decrypted = decrypt_token(enc)
                assert "Confidential architectural decision" in decrypted


# ── 3. Semantic Retrieval & Link Boosting ───────────────────────────
def test_semantic_retrieval_and_jira_boost():
    env = _create_test_env()

    # Document 1: Jira issue with key PROJ-999
    doc_id1 = index_document(
        org_id=env["org_id"],
        source_id=env["jira_src_id"],
        source_type="jira",
        kind="jira_issue",
        external_id="PROJ-999",
        title="PROJ-999 Payment gateway outage",
        content="Incident PROJ-999 payment gateway timeout on stripe checkout.",
        visibility="org"
    )

    # Document 2: General documentation
    doc_id2 = index_document(
        org_id=env["org_id"],
        source_id=env["doc_src_id"],
        source_type="upload",
        kind="upload",
        external_id="pay-guide",
        title="Payment Setup Guide",
        content="How to configure payment gateway API keys.",
        visibility="org"
    )

    # Retrieval mentioning PROJ-999 must boost doc_id1 to the top
    results = retrieve_context(
        org_id=env["org_id"],
        acting_user_id=env["user_id"],
        query_text="We are investigating issue PROJ-999 payment timeout.",
        k=3
    )

    assert len(results.citations) > 0
    top_result = results.citations[0]
    assert top_result["document_id"] == doc_id1
    assert "PROJ-999" in top_result["label"]


# ── 4. Zero-Leakage Privacy Invariants ──────────────────────────────
def test_zero_leakage_cross_user_private_gmail():
    """Private Gmail context of User A MUST NEVER be returned to User B in the same org."""
    env = _create_test_env()
    user_a = env["user_id"]
    user_b = env["user2_id"]

    # User A indexes private email
    doc_id = index_document(
        org_id=env["org_id"],
        source_id=env["gmail_src_id"],
        source_type="gmail",
        kind="email",
        external_id="msg-101",
        title="Private Performance Review",
        content="Confidential compensation and bonus discussion for User A.",
        visibility="private_user",
        owner_user_id=user_a
    )

    # User B queries in the same organization
    results_for_b = retrieve_context(
        org_id=env["org_id"],
        acting_user_id=user_b,
        query_text="compensation and bonus discussion",
        k=5
    )
    assert all(r["document_id"] != doc_id for r in results_for_b.citations)

    # User A queries - should see their own private email
    results_for_a = retrieve_context(
        org_id=env["org_id"],
        acting_user_id=user_a,
        query_text="compensation and bonus discussion",
        k=5
    )
    assert any(r["document_id"] == doc_id for r in results_for_a.citations)


def test_zero_leakage_cross_tenant_isolation():
    """Tenant A documents MUST NEVER be returned to Tenant B."""
    env_a = _create_test_env()
    env_b = _create_test_env()

    doc_id = index_document(
        org_id=env_a["org_id"],
        source_id=env_a["doc_src_id"],
        source_type="upload",
        kind="upload",
        external_id="sec-roadmap",
        title="Org A Strategic Roadmap",
        content="Super secret acquisition roadmap for Company Alpha.",
        visibility="org"
    )

    # Org B queries
    results_b = retrieve_context(
        org_id=env_b["org_id"],
        acting_user_id=env_b["user_id"],
        query_text="acquisition roadmap for Company Alpha",
        k=5
    )
    assert all(r["document_id"] != doc_id for r in results_b.citations)


# ── 5. Webhook Security Tests ───────────────────────────────────────
def test_slack_webhook_signature_verification(test_client):
    body = b'{"type": "url_verification", "challenge": "test_challenge_123"}'
    timestamp = str(int(time.time()))
    sig_basestring = f"v0:{timestamp}:{body.decode('utf-8')}".encode('utf-8')
    signing_secret = b"test_slack_signing_secret"

    signature = "v0=" + hmac.new(signing_secret, sig_basestring, hashlib.sha256).hexdigest()

    with patch.dict("os.environ", {"SLACK_SIGNING_SECRET": "test_slack_signing_secret"}):
        res = test_client.post(
            "/webhooks/slack/events",
            content=body,
            headers={
                "x-slack-request-timestamp": timestamp,
                "x-slack-signature": signature,
                "content-type": "application/json"
            }
        )
        assert res.status_code == 200
        assert res.json().get("challenge") == "test_challenge_123"


def test_jira_webhook_invalid_token(test_client):
    res = test_client.post(
        "/webhooks/jira/invalid-token-12345",
        json={"webhookEvent": "jira:issue_updated"}
    )
    assert res.status_code == 404


# ── 6. Gmail Settings & Purge ───────────────────────────────────────
def test_gmail_context_toggle_and_purge():
    env = _create_test_env()
    test_user_id = env["user_id"]
    test_org_id = env["org_id"]

    # Initially false
    assert get_gmail_context_setting(test_user_id) is False

    # Enable
    toggle_gmail_context_setting(test_org_id, test_user_id, True)
    assert get_gmail_context_setting(test_user_id) is True

    # Index a private email
    doc_id = index_document(
        org_id=test_org_id,
        source_id=env["gmail_src_id"],
        source_type="gmail",
        kind="email",
        external_id="msg-purge-99",
        title="Email to Purge",
        content="Content to be permanently purged.",
        visibility="private_user",
        owner_user_id=test_user_id
    )

    # Purge
    deleted_count = purge_user_private_context(test_org_id, test_user_id)
    assert deleted_count >= 1

    # Verify not retrievable
    results = retrieve_context(
        org_id=test_org_id,
        acting_user_id=test_user_id,
        query_text="Content to be permanently purged",
        k=5
    )
    assert all(r["document_id"] != doc_id for r in results.citations)
