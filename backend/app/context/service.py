"""
Context Ingestion & Storage Service (Spec 04 §6, §7, §8)
=========================================================

Handles document indexing, encryption, chunk embedding, explicit link discovery,
and lifecycle operations (deletion, purge, settings).
STRICT INVARIANT: Plaintext content is never persisted unencrypted or sent to Redis.
"""

import os
import re
import json
import uuid
import time
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone, timedelta

from app.database import get_db_connection, get_redis_client
from app.broker.encryption import encrypt_token, decrypt_token
from app.context.embedder import get_embedder
from app.context.chunking import clean_for_index, chunk_text, hash_content

logger = logging.getLogger("maileo.context.service")

RE_JIRA_KEY = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
RE_URL = re.compile(r"https?://[^\s<>\"']+")


def invalidate_context_cache(org_id: str):
    """Increments the per-organization context version in Redis to invalidate RAG caches."""
    r = get_redis_client()
    if r:
        try:
            r.incr(f"ctx_version:{org_id}")
        except Exception:
            pass


def index_document(
    *,
    org_id: str,
    source_id: str,
    source_type: str,
    kind: str,
    external_id: str,
    title: str,
    content: str,
    visibility: str = "org",
    owner_user_id: Optional[str] = None,
    thread_key: Optional[str] = None,
    url: Optional[str] = None,
    occurred_at: Optional[datetime] = None,
    expires_at: Optional[datetime] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """
    Cleans, encrypts, chunks, embeds, and stores a document in context_documents & context_chunks.
    Discovers explicit links (Jira keys, URLs) and updates daily counters.
    """
    if not content or not content.strip():
        return None

    cleaned_content = clean_for_index(content)
    if not cleaned_content:
        return None

    c_hash = hash_content(cleaned_content)
    conn = get_db_connection()
    try:
        cur = conn.cursor()

        # Deduplication check within the source
        cur.execute(
            "SELECT id, content_hash FROM context_documents WHERE source_id = %s AND external_id = %s",
            (source_id, external_id)
        )
        existing = cur.fetchone()
        if existing:
            if existing[1] == c_hash:
                logger.debug(f"Document {external_id} content unchanged; skipping re-index.")
                return existing[0]
            # Update existing document: delete existing chunks first
            doc_id = existing[0]
            cur.execute("DELETE FROM context_chunks WHERE document_id = %s", (doc_id,))
        else:
            doc_id = str(uuid.uuid4())

        raw_title_enc = encrypt_token(title) if title else None
        raw_content_enc = encrypt_token(cleaned_content)
        title_enc = raw_title_enc.decode("utf-8") if isinstance(raw_title_enc, bytes) else raw_title_enc
        content_enc = raw_content_enc.decode("utf-8") if isinstance(raw_content_enc, bytes) else raw_content_enc
        meta_json = json.dumps(metadata or {})
        occ_at = occurred_at or datetime.now(timezone.utc)

        if existing:
            cur.execute("""
                UPDATE context_documents
                SET title_enc = %s, content_enc = %s, content_hash = %s, url = %s,
                    occurred_at = %s, expires_at = %s, metadata = %s, ingested_at = now()
                WHERE id = %s
            """, (title_enc, content_enc, c_hash, url, occ_at, expires_at, meta_json, doc_id))
        else:
            cur.execute("""
                INSERT INTO context_documents (
                    id, organization_id, source_id, visibility, owner_user_id,
                    kind, external_id, thread_key, title_enc, content_enc,
                    content_hash, url, occurred_at, ingested_at, expires_at, metadata
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, now(), %s, %s
                )
            """, (
                doc_id, org_id, source_id, visibility, owner_user_id,
                kind, external_id, thread_key, title_enc, content_enc,
                c_hash, url, occ_at, expires_at, meta_json
            ))

        # Chunking & Embedding
        chunks = chunk_text(cleaned_content)
        embedder = get_embedder()
        embeddings = embedder.embed_documents(chunks)

        for idx, (chunk_text_str, emb) in enumerate(zip(chunks, embeddings)):
            raw_chunk_enc = encrypt_token(chunk_text_str)
            chunk_enc = raw_chunk_enc.decode("utf-8") if isinstance(raw_chunk_enc, bytes) else raw_chunk_enc
            token_count = max(1, len(chunk_text_str) // 4)
            emb_str = str(emb)
            cur.execute("""
                INSERT INTO context_chunks (
                    id, organization_id, document_id, source_type, visibility,
                    owner_user_id, chunk_index, content_enc, token_count,
                    embedding, embedding_model, occurred_at, expires_at
                ) VALUES (
                    gen_random_uuid(), %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s::vector, %s, %s, %s
                )
                ON CONFLICT (document_id, chunk_index) DO UPDATE
                SET content_enc = EXCLUDED.content_enc,
                    embedding = EXCLUDED.embedding,
                    embedding_model = EXCLUDED.embedding_model,
                    token_count = EXCLUDED.token_count
            """, (
                org_id, doc_id, source_type, visibility,
                owner_user_id, idx, chunk_enc, token_count,
                emb_str, embedder.model_name, occ_at, expires_at
            ))

        # Explicit Links Discovery
        jira_keys = set(RE_JIRA_KEY.findall(cleaned_content))
        if thread_key and RE_JIRA_KEY.match(thread_key):
            jira_keys.add(thread_key)

        for jk in jira_keys:
            cur.execute("""
                SELECT id FROM context_documents
                WHERE organization_id = %s AND (external_id = %s OR thread_key = %s) AND id <> %s
            """, (org_id, jk, jk, doc_id))
            for (target_doc_id,) in cur.fetchall():
                cur.execute("""
                    INSERT INTO context_links (organization_id, from_document_id, to_document_id, reason, created_at)
                    VALUES (%s, %s, %s, 'jira_key', now())
                    ON CONFLICT DO NOTHING
                """, (org_id, doc_id, target_doc_id))

        # Update Daily Counters
        today = datetime.now(timezone.utc).date()
        cur.execute("""
            INSERT INTO context_daily_counters (organization_id, day, source_type, docs, chunks, dropped)
            VALUES (%s, %s, %s, 1, %s, 0)
            ON CONFLICT (organization_id, day, source_type) DO UPDATE
            SET docs = context_daily_counters.docs + 1,
                chunks = context_daily_counters.chunks + EXCLUDED.chunks
        """, (org_id, today, source_type, len(chunks)))

        if hasattr(conn, "commit"):
            conn.commit()

        invalidate_context_cache(org_id)
        return doc_id

    except Exception as e:
        if hasattr(conn, "rollback"):
            conn.rollback()
        logger.error(f"Failed to index document {external_id}: {e}")
        raise e
    finally:
        conn.close()


def delete_document(org_id: str, doc_id: str, acting_user_id: Optional[str] = None) -> bool:
    """Deletes a document and its cascading chunks with visibility verification."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        query = "DELETE FROM context_documents WHERE organization_id = %s AND id = %s"
        params = [org_id, doc_id]
        if acting_user_id:
            query += " AND (visibility = 'org' OR owner_user_id = %s)"
            params.append(acting_user_id)
        cur.execute(query, tuple(params))
        deleted = cur.rowcount > 0
        if hasattr(conn, "commit"):
            conn.commit()
        if deleted:
            invalidate_context_cache(org_id)
        return deleted
    finally:
        conn.close()


def delete_source(org_id: str, source_id: str) -> bool:
    """Deletes a context source and all cascading documents and chunks."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM context_sources WHERE organization_id = %s AND id = %s", (org_id, source_id))
        deleted = cur.rowcount > 0
        if hasattr(conn, "commit"):
            conn.commit()
        if deleted:
            invalidate_context_cache(org_id)
        return deleted
    finally:
        conn.close()


def purge_user_private_context(org_id: str, user_id: str) -> int:
    """Hard-deletes all private context documents and chunks owned by a user."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM context_documents WHERE organization_id = %s AND owner_user_id = %s AND visibility = 'private_user'",
            (org_id, user_id)
        )
        count = cur.rowcount
        if hasattr(conn, "commit"):
            conn.commit()
        if count > 0:
            invalidate_context_cache(org_id)
        return count
    finally:
        conn.close()


def get_gmail_context_setting(user_id: str) -> bool:
    """Returns whether Gmail context indexing is enabled for the user."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT gmail_context_enabled FROM user_context_settings WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        return bool(row[0]) if row else False
    finally:
        conn.close()


def toggle_gmail_context_setting(org_id: str, user_id: str, enabled: bool) -> bool:
    """Toggles user's Gmail context indexing. When disabled, purges user's indexed email context."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO user_context_settings (user_id, organization_id, gmail_context_enabled, updated_at)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (user_id) DO UPDATE
            SET gmail_context_enabled = EXCLUDED.gmail_context_enabled, updated_at = now()
        """, (user_id, org_id, enabled))

        if not enabled:
            # Purge existing Gmail context for this user
            cur.execute("""
                DELETE FROM context_documents d
                USING context_sources s
                WHERE d.source_id = s.id
                  AND s.source_type = 'gmail'
                  AND d.owner_user_id = %s
                  AND d.organization_id = %s
            """, (user_id, org_id))

        if hasattr(conn, "commit"):
            conn.commit()

        invalidate_context_cache(org_id)
        return True
    finally:
        conn.close()
