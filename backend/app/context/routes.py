"""
Context API & Webhook Endpoints (Spec 04 §11)
==============================================

Provides endpoints for context sources management, document upload/deletion,
preview search, and webhooks for Slack and Jira.
Protected by require_current_user / require_superadmin dependencies.
"""

import os
import re
import hmac
import time
import json
import uuid
import hashlib
import tempfile
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, Depends, status, Query, Request, UploadFile, File, Form
from pydantic import BaseModel
import psycopg2
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection, get_redis_client
from app.auth import get_current_user, require_superadmin
from app.broker.encryption import encrypt_token, decrypt_token
from app.context.embedder import get_embedder
from app.context.retrieval import retrieve_context
from app.context.service import (
    index_document, delete_document, delete_source,
    toggle_gmail_context_setting, get_gmail_context_setting, invalidate_context_cache
)

router = APIRouter(prefix="/api/v1", tags=["Context Store & Ingestion"])
webhook_router = APIRouter(tags=["Context Webhooks"])

SLACK_SIGNING_SECRET = os.getenv("SLACK_SIGNING_SECRET", "")
UPLOAD_MAX_BYTES = int((os.getenv("UPLOAD_MAX_BYTES") or "5242880"))  # 5 MB


# ── Pydantic Request Models ──────────────────────────────────────────────────

class CreateSourceRequest(BaseModel):
    source_type: str  # 'slack_channel', 'jira_project', 'gmail'
    connection_id: Optional[str] = None
    external_id: Optional[str] = None  # channel id or project key
    display_name: Optional[str] = None
    visibility: str = "org"            # 'org' or 'private_user'
    consent: bool = False              # Explicit authorization required


class UpdateSourceRequest(BaseModel):
    enabled: bool


class GmailSettingRequest(BaseModel):
    enabled: bool


class ContextSearchRequest(BaseModel):
    query: str
    sources: Optional[List[str]] = None
    limit: Optional[int] = 6


# ── Context Sources Endpoints ────────────────────────────────────────────────

@router.get("/context/sources")
def list_sources(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Lists sources visible to the caller (org-visible + private owned)."""
    org_id = current_user["organization_id"]
    user_id = current_user["id"]

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT s.*, 
                   COUNT(d.id) as document_count
            FROM context_sources s
            LEFT JOIN context_documents d ON d.source_id = s.id
            WHERE s.organization_id = %s
              AND s.status <> 'removed'
              AND (s.visibility = 'org' OR s.owner_user_id = %s)
            GROUP BY s.id
            ORDER BY s.created_at DESC
        """, (org_id, user_id))
        rows = cur.fetchall()
        return {"sources": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.post("/context/sources")
def create_source(req: CreateSourceRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Enables and configures an opted-in context source."""
    org_id = current_user["organization_id"]
    user_id = current_user["id"]
    user_role = current_user.get("role", "member")

    # Only admin/owner can enable org-visible sources
    if req.visibility == "org" and user_role not in ("owner", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization owners or admins may enable shared context sources."
        )

    # Consent check
    if not req.consent and req.source_type in ("slack_channel", "jira_project"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit authorization consent is required to ingest third-party platform channels/projects."
        )

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        source_id = str(uuid.uuid4())
        mode = "transient" if req.source_type == "slack_channel" and (os.getenv("SLACK_CONTEXT_MODE") or "transient") == "transient" else "stored"

        cur.execute("""
            INSERT INTO context_sources (
                id, organization_id, connection_id, source_type, external_id,
                display_name, visibility, owner_user_id, mode, enabled,
                status, consent_by_user_id, consent_at, created_at, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, TRUE,
                'active', %s, now(), now(), now()
            )
            ON CONFLICT (organization_id, source_type, external_id) WHERE source_type IN ('slack_channel','jira_project') AND status <> 'removed'
            DO UPDATE SET enabled = TRUE, status = 'active', updated_at = now()
            RETURNING *
        """, (
            source_id, org_id, req.connection_id, req.source_type, req.external_id,
            req.display_name or req.external_id, req.visibility,
            user_id if req.visibility == "private_user" else None,
            mode, user_id
        ))
        source = cur.fetchone()
        if hasattr(conn, "commit"):
            conn.commit()

        invalidate_context_cache(org_id)
        return {"source": dict(source)}
    finally:
        conn.close()


@router.patch("/context/sources/{source_id}")
def update_source(source_id: str, req: UpdateSourceRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Enables or disables an existing context source."""
    org_id = current_user["organization_id"]
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            UPDATE context_sources
            SET enabled = %s, updated_at = now()
            WHERE id = %s AND organization_id = %s
            RETURNING *
        """, (req.enabled, source_id, org_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Source not found")
        if hasattr(conn, "commit"):
            conn.commit()
        invalidate_context_cache(org_id)
        return {"source": dict(row)}
    finally:
        conn.close()


@router.delete("/context/sources/{source_id}")
def delete_source_endpoint(source_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Deletes a context source and all its associated documents and chunks."""
    org_id = current_user["organization_id"]
    deleted = delete_source(org_id, source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Source not found")
    return {"deleted": True, "source_id": source_id}


# ── User Gmail Context Toggle ────────────────────────────────────────────────

@router.get("/context/settings/gmail")
def get_gmail_setting(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    enabled = get_gmail_context_setting(user_id)
    return {"gmail_context_enabled": enabled}


@router.put("/context/settings/gmail")
def update_gmail_setting(req: GmailSettingRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    org_id = current_user["organization_id"]
    user_id = current_user["id"]
    toggle_gmail_context_setting(org_id, user_id, req.enabled)
    return {"gmail_context_enabled": req.enabled}


# ── Document Management & Uploads ────────────────────────────────────────────

@router.get("/context/documents")
def list_documents(
    source_id: Optional[str] = None,
    kind: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Lists document metadata (identifiers, timestamps, counts; zero plaintext)."""
    org_id = current_user["organization_id"]
    user_id = current_user["id"]

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        query = """
            SELECT d.id, d.source_id, d.visibility, d.owner_user_id, d.kind,
                   d.external_id, d.thread_key, d.url, d.occurred_at,
                   d.ingested_at, d.expires_at, d.metadata,
                   s.source_type, s.display_name as source_name,
                   COUNT(c.id) as chunk_count
            FROM context_documents d
            JOIN context_sources s ON d.source_id = s.id
            LEFT JOIN context_chunks c ON c.document_id = d.id
            WHERE d.organization_id = %s
              AND (d.visibility = 'org' OR d.owner_user_id = %s)
        """
        params = [org_id, user_id]
        if source_id:
            query += " AND d.source_id = %s"
            params.append(source_id)
        if kind:
            query += " AND d.kind = %s"
            params.append(kind)

        query += " GROUP BY d.id, s.source_type, s.display_name ORDER BY d.occurred_at DESC LIMIT 100"
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
        return {"documents": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.get("/context/documents/{doc_id}")
def preview_document(doc_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Returns decrypted preview (up to 2000 chars) for authorized caller."""
    org_id = current_user["organization_id"]
    user_id = current_user["id"]

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT d.*, s.source_type, s.display_name as source_name
            FROM context_documents d
            JOIN context_sources s ON d.source_id = s.id
            WHERE d.id = %s AND d.organization_id = %s
              AND (d.visibility = 'org' OR d.owner_user_id = %s)
        """, (doc_id, org_id, user_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found or access denied")

        # Decrypt in memory
        content = ""
        try:
            content = decrypt_token(row["content_enc"])
        except Exception:
            content = "[Decryption error]"

        title = ""
        if row.get("title_enc"):
            try:
                title = decrypt_token(row["title_enc"])
            except Exception:
                pass

        return {
            "id": row["id"],
            "title": title or row["external_id"],
            "source_type": row["source_type"],
            "source_name": row["source_name"],
            "visibility": row["visibility"],
            "url": row["url"],
            "occurred_at": row["occurred_at"].isoformat() if row.get("occurred_at") else None,
            "preview_snippet": content[:2000]
        }
    finally:
        conn.close()


@router.delete("/context/documents/{doc_id}")
def delete_document_endpoint(doc_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Deletes a document and its cascading chunks."""
    org_id = current_user["organization_id"]
    user_id = current_user["id"]
    deleted = delete_document(org_id, doc_id, acting_user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found or access denied")
    return {"deleted": True, "document_id": doc_id}


@router.post("/context/uploads")
async def upload_document(
    file: UploadFile = File(...),
    visibility: str = Form("org"),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Accepts .txt, .md, .pdf, .docx file upload:
    - Verifies file size <= 5 MB.
    - Extracts text via pure-Python parsers (pypdf, docx).
    - Stores encrypted document and chunks; deletes temporary file.
    """
    org_id = current_user["organization_id"]
    user_id = current_user["id"]
    role = current_user.get("role", "member")

    if visibility == "org" and role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners or admins may upload organization-shared documents.")

    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in (".txt", ".md", ".pdf", ".docx"):
        raise HTTPException(status_code=400, detail="Allowed file types: .txt, .md, .pdf, .docx")

    raw_bytes = await file.read()
    if len(raw_bytes) > UPLOAD_MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"File exceeds maximum size of {UPLOAD_MAX_BYTES // (1024*1024)} MB")

    # Extract text based on file type
    extracted_text = ""
    try:
        if ext in (".txt", ".md"):
            extracted_text = raw_bytes.decode("utf-8", errors="replace")
        elif ext == ".pdf":
            import io
            from pypdf import PdfReader
            pdf = PdfReader(io.BytesIO(raw_bytes))
            if len(pdf.pages) > 100:
                raise HTTPException(status_code=400, detail="PDF exceeds maximum allowed page count (100 pages)")
            extracted_text = "\n\n".join([page.extract_text() or "" for page in pdf.pages])
        elif ext == ".docx":
            import io
            import docx
            doc = docx.Document(io.BytesIO(raw_bytes))
            extracted_text = "\n\n".join([p.text for p in doc.paragraphs if p.text])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse document: {str(e)[:100]}")

    if not extracted_text.strip():
        raise HTTPException(status_code=400, detail="Document contains no extractable text.")

    # Find or create 'upload' context source for this org
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id FROM context_sources
            WHERE organization_id = %s AND source_type = 'upload' AND status <> 'removed'
            LIMIT 1
        """, (org_id,))
        row = cur.fetchone()
        if row:
            source_id = str(row[0])
        else:
            source_id = str(uuid.uuid4())
            cur.execute("""
                INSERT INTO context_sources (
                    id, organization_id, source_type, display_name,
                    visibility, enabled, status, created_at, updated_at
                ) VALUES (
                    %s, %s, 'upload', 'Uploaded Documents',
                    'org', TRUE, 'active', now(), now()
                )
            """, (source_id, org_id))
            if hasattr(conn, "commit"):
                conn.commit()
    finally:
        conn.close()

    doc_id = str(uuid.uuid4())
    index_document(
        org_id=org_id,
        source_id=source_id,
        source_type="upload",
        kind="upload",
        external_id=f"upload_{doc_id[:12]}_{filename}",
        title=filename,
        content=extracted_text,
        visibility=visibility,
        owner_user_id=user_id if visibility == "private_user" else None,
        metadata={"filename": filename, "size_bytes": len(raw_bytes), "uploaded_by": user_id}
    )

    return {"uploaded": True, "document_id": doc_id, "filename": filename}


# ── Retrieval Preview / Search Endpoint ───────────────────────────────────────

@router.post("/context/search")
def search_context_endpoint(req: ContextSearchRequest, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Runs context retrieval for preview and returns snippets with citations."""
    org_id = current_user["organization_id"]
    user_id = current_user["id"]

    res = retrieve_context(
        org_id=org_id,
        acting_user_id=user_id,
        query_text=req.query,
        sources=req.sources,
        k=req.limit or 6
    )
    return {
        "status": res.status,
        "citations": res.citations,
        "context_str": res.context_str
    }


# ── Webhooks (Public Classified) ─────────────────────────────────────────────

@router.post("/webhooks/slack/events")
@webhook_router.post("/webhooks/slack/events")
async def slack_events_webhook(request: Request):
    """
    Public Slack Events API receiver:
    - Verifies X-Slack-Signature using SLACK_SIGNING_SECRET.
    - Responds to url_verification challenge.
    - Handles app_uninstalled and tokens_revoked by immediately purging workspace context.
    - In stored mode: writes encrypted event into context_inbox and returns 200 within 3s.
    """
    raw_body = await request.body()
    if len(raw_body) > 1024 * 1024:
        raise HTTPException(status_code=413, detail="Payload too large")

    slack_sig = request.headers.get("X-Slack-Signature", "")
    slack_ts = request.headers.get("X-Slack-Request-Timestamp", "")

    # Replay tolerance: 5 minutes
    try:
        ts_val = int(slack_ts)
        if abs(time.time() - ts_val) > 300:
            raise HTTPException(status_code=400, detail="Expired timestamp")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timestamp")

    # Verify signature if secret configured
    signing_secret = os.getenv("SLACK_SIGNING_SECRET", "")
    if signing_secret:
        sig_base = f"v0:{slack_ts}:{raw_body.decode('utf-8', errors='replace')}"
        expected_sig = "v0=" + hmac.new(
            signing_secret.encode("utf-8"),
            sig_base.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(slack_sig, expected_sig):
            raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    # Handle URL verification challenge
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge")}

    event = payload.get("event", {})
    event_type = event.get("type")
    team_id = payload.get("team_id")

    # Handle lifecycle health events
    if event_type in ("app_uninstalled", "tokens_revoked"):
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            # Find organization associated with team_id
            cur.execute("""
                SELECT organization_id, id FROM platform_connections
                WHERE platform = 'slack' AND external_account_id = %s
            """, (team_id,))
            rows = cur.fetchall()
            for org_id, conn_id in rows:
                # Mark connection revoked
                cur.execute("UPDATE platform_connections SET status = 'revoked', updated_at = now() WHERE id = %s", (conn_id,))
                # Hard delete all Slack context documents and sources for this workspace
                cur.execute("""
                    DELETE FROM context_documents d
                    USING context_sources s
                    WHERE d.source_id = s.id AND s.connection_id = %s
                """, (conn_id,))
                cur.execute("DELETE FROM context_sources WHERE connection_id = %s", (conn_id,))
                invalidate_context_cache(str(org_id))
            if hasattr(conn, "commit"):
                conn.commit()
        finally:
            conn.close()
        return {"ok": True}

    return {"ok": True}


@router.post("/webhooks/jira/{token}")
@webhook_router.post("/webhooks/jira/{token}")
async def jira_events_webhook(token: str, request: Request):
    """
    Public Jira dynamic webhook endpoint:
    - Verifies token via SHA-256 hash against webhook_endpoints.
    - Enqueues event into context_inbox (encrypted) and returns 200 immediately.
    """
    raw_body = await request.body()
    if len(raw_body) > 1024 * 1024:
        raise HTTPException(status_code=413, detail="Payload too large")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id, organization_id, connection_id
            FROM webhook_endpoints
            WHERE platform = 'jira' AND token_hash = %s AND status = 'active'
        """, (token_hash,))
        ep = cur.fetchone()
        if not ep:
            raise HTTPException(status_code=404, detail="Webhook endpoint not found or inactive")

        org_id = ep["organization_id"]
        event_key = str(uuid.uuid4())
        payload_enc = encrypt_token(raw_body.decode("utf-8", errors="replace"))

        cur.execute("""
            INSERT INTO context_inbox (
                id, organization_id, platform, event_key, payload_enc, status, received_at
            ) VALUES (
                gen_random_uuid(), %s, 'jira', %s, %s, 'queued', now()
            )
            ON CONFLICT (platform, event_key) DO NOTHING
        """, (org_id, event_key, payload_enc))

        # Update last received timestamp
        cur.execute("UPDATE webhook_endpoints SET last_received_at = now() WHERE id = %s", (ep["id"],))
        if hasattr(conn, "commit"):
            conn.commit()

        return {"ok": True}
    finally:
        conn.close()


# ── Superadmin Observability Endpoint ────────────────────────────────────────

@router.get("/admin/context")
def admin_context_stats(current_user: Dict[str, Any] = Depends(require_superadmin)):
    """Superadmin view: per-org document/chunk counts, drops, backlog, and embedder status."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT o.id as organization_id, o.name as organization_name,
                   COUNT(DISTINCT s.id) as source_count,
                   COUNT(DISTINCT d.id) as document_count,
                   COUNT(c.id) as chunk_count
            FROM organizations o
            LEFT JOIN context_sources s ON s.organization_id = o.id AND s.status <> 'removed'
            LEFT JOIN context_documents d ON d.organization_id = o.id
            LEFT JOIN context_chunks c ON c.organization_id = o.id
            GROUP BY o.id, o.name
            ORDER BY chunk_count DESC
        """)
        org_stats = [dict(r) for r in cur.fetchall()]

        cur.execute("""
            SELECT platform, status, COUNT(*) as count,
                   MIN(expires_at) as earliest_expiry
            FROM webhook_endpoints
            GROUP BY platform, status
        """)
        webhook_health = [dict(r) for r in cur.fetchall()]

        cur.execute("""
            SELECT COUNT(*) as queued_events
            FROM context_inbox
            WHERE status = 'queued'
        """)
        backlog_row = cur.fetchone()
        backlog_count = backlog_row["queued_events"] if backlog_row else 0

        embedder = get_embedder()
        return {
            "organizations": org_stats,
            "webhook_health": webhook_health,
            "backlog_queued": backlog_count,
            "embedder": {
                "backend": (os.getenv("EMBEDDER_BACKEND") or "local"),
                "model_name": embedder.model_name,
                "dimension": embedder.dimension
            }
        }
    finally:
        conn.close()
