"""
Unit Tests for Spec 02 §12: Gmail Ingestion Poller & Pipeline Refactor
======================================================================
"""

import os
import uuid
import json
import base64
import pytest
import asyncio
import httpx
import psycopg2
from psycopg2.extras import RealDictCursor

from app.ingestion.gmail_poller import poll_gmail_connection, _extract_body_text
from app.broker.encryption import encrypt_token

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


def test_extract_body_text():
    # Plain text part
    encoded = base64.urlsafe_b64encode(b"Please approve the attached contract.").decode("ascii")
    payload = {
        "mimeType": "text/plain",
        "body": {"data": encoded}
    }
    extracted = _extract_body_text(payload)
    assert "Please approve the attached contract." in extracted

    # HTML fallback
    html_encoded = base64.urlsafe_b64encode(b"<p>Meeting at <b>3 PM</b></p>").decode("ascii")
    html_payload = {
        "mimeType": "text/html",
        "body": {"data": html_encoded}
    }
    html_extracted = _extract_body_text(html_payload)
    assert "Meeting at" in html_extracted
    assert "3 PM" in html_extracted


def test_gmail_poller_with_fake_api(monkeypatch):
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=RealDictCursor)

    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    conn_id = str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)", (org_id, "Gmail Org", f"org-{org_id[:8]}"))
    cur.execute("INSERT INTO users (id, organization_id, email, status) VALUES (%s, %s, %s, 'active')", (user_id, org_id, f"u-{user_id[:8]}@test.com"))

    # Active Google connection with initial history_id
    initial_history_id = "100500"
    connected_email = "myemail@company.com"
    cur.execute("""
        INSERT INTO platform_connections (
            id, organization_id, user_id, scope, platform, external_account_id,
            external_account_label, capabilities, encrypted_access_token,
            status, consent_granted_at
        ) VALUES (
            %s, %s, %s, 'user', 'google', 'g-123',
            %s, ARRAY['gmail', 'calendar'], %s,
            'active', now()
        )
    """, (conn_id, org_id, user_id, connected_email, encrypt_token("fake-token")))

    cur.execute("""
        INSERT INTO gmail_sync_state (connection_id, organization_id, history_id)
        VALUES (%s, %s, %s)
    """, (conn_id, org_id, initial_history_id))

    # Mock pipeline entry function so we don't invoke full LangGraph LLM in unit test
    ingested_emails = []
    import app.ingestion.gmail_poller as gp
    def mock_process(uid, oid, cid, email_dict):
        ingested_emails.append(email_dict)
        return {"status": "success"}

    monkeypatch.setattr(gp, "process_incoming_email", mock_process)

    # Fake Gmail API responses via MockTransport
    def fake_gmail_handler(request: httpx.Request):
        url = str(request.url)
        if "/history" in url:
            # Return 2 messagesAdded: msg_1 (valid), msg_2 (sent by self)
            return httpx.Response(200, json={
                "historyId": "100600",
                "history": [
                    {
                        "messagesAdded": [
                            {"message": {"id": "msg_001"}},
                            {"message": {"id": "msg_002"}}
                        ]
                    }
                ]
            })
        elif "/messages/msg_001" in url:
            return httpx.Response(200, json={
                "id": "msg_001",
                "labelIds": ["INBOX"],
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "From", "value": "client@example.com"},
                        {"name": "Subject", "value": "Project status update"},
                        {"name": "Date", "value": "Wed, 18 Nov 2026 12:00:00 GMT"}
                    ],
                    "body": {"data": base64.urlsafe_b64encode(b"Everything is on track.").decode("ascii")}
                }
            })
        elif "/messages/msg_002" in url:
            # Sent by self -> should be skipped!
            return httpx.Response(200, json={
                "id": "msg_002",
                "labelIds": ["INBOX", "SENT"],
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "From", "value": connected_email},
                        {"name": "Subject", "value": "Self email"}
                    ],
                    "body": {"data": base64.urlsafe_b64encode(b"Notes to self.").decode("ascii")}
                }
            })
        return httpx.Response(404)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(fake_gmail_handler))

    async def _run():
        # 1. First poll cycle -> should ingest msg_001, skip msg_002
        count = await poll_gmail_connection(conn_id, http_client=mock_client, enqueue_tasks=False)
        assert count == 1
        assert len(ingested_emails) == 1
        assert ingested_emails[0]["subject"] == "Project status update"
        assert ingested_emails[0]["sender_email"] == "client@example.com"

        # Verify ingested_messages table has msg_001
        cur.execute("SELECT gmail_message_id FROM ingested_messages WHERE connection_id = %s", (conn_id,))
        rows = [r["gmail_message_id"] for r in cur.fetchall()]
        assert "msg_001" in rows

        # Verify historyId advanced to 100600
        cur.execute("SELECT history_id FROM gmail_sync_state WHERE connection_id = %s", (conn_id,))
        assert cur.fetchone()["history_id"] == "100600"

        # 2. Duplicate check: Running poll again with same messages -> zero new ingestions
        count2 = await poll_gmail_connection(conn_id, http_client=mock_client, enqueue_tasks=False)
        assert count2 == 0
        assert len(ingested_emails) == 1  # Unchanged!

    asyncio.run(_run())

    # Clean up
    cur.execute("DELETE FROM ingested_messages WHERE connection_id = %s", (conn_id,))
    cur.execute("DELETE FROM gmail_sync_state WHERE connection_id = %s", (conn_id,))
    cur.execute("DELETE FROM platform_connections WHERE id = %s", (conn_id,))
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
    cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
    conn.close()


def test_extract_pdf_and_image_attachments():
    from app.ingestion.gmail_poller import _extract_attachment_summaries

    # Minimal valid PDF containing "Invoice 1042"
    minimal_pdf = (
        b"%PDF-1.1\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
        b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 10 100 Td (Invoice 1042) Tj ET\nendstream\nendobj\n"
        b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000056 00000 n \n0000000111 00000 n \n0000000229 00000 n \n0000000321 00000 n \n"
        b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n390\n%%EOF\n"
    )
    pdf_b64 = base64.urlsafe_b64encode(minimal_pdf).decode("ascii")
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {"mimeType": "application/pdf", "filename": "invoice.pdf", "body": {"data": pdf_b64, "size": len(minimal_pdf)}},
            {"mimeType": "image/png", "filename": "receipt.png", "body": {"size": 2048}},
        ],
    }
    summary = _extract_attachment_summaries(payload)
    assert "[PDF: invoice.pdf]" in summary
    assert "Invoice 1042" in summary
    assert "[Image: receipt.png (image/png, 2048 bytes)]" in summary
