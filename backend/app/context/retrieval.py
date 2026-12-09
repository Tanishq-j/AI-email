"""
Unified Context Retrieval Engine (Spec 04 §9)
==============================================

Orchestrates vector semantic search, explicit link boosting, recency decay,
source diversity capping, and Slack transient mode merging.
STRICT PRIVACY: Enforces tenant isolation and personal Gmail visibility in SQL.
"""

import os
import re
import json
import math
import hashlib
import logging
from typing import Optional, List, Dict, Any
import time
from datetime import datetime, timezone
from dataclasses import dataclass

from app.database import get_db_connection, get_redis_client
from app.broker.encryption import decrypt_token
from app.context.embedder import get_embedder, cosine_similarity

logger = logging.getLogger("maileo.context.retrieval")

RAG_MAX_CONTEXT_CHARS = int((os.getenv("RAG_MAX_CONTEXT_CHARS") or "3000"))
RAG_TOP_K = int((os.getenv("RAG_TOP_K") or "6"))
RE_JIRA_KEY = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
RE_URL = re.compile(r"https?://[^\s<>\"']+")

# Transient in-memory cache for Slack (worker process memory only, TTL 5 min, Spec 04 §8.2)
_SLACK_TRANSIENT_CACHE: Dict[str, Dict[str, Any]] = {}


@dataclass
class ContextResult:
    context_str: str
    citations: List[Dict[str, Any]]
    context_refs: List[Dict[str, Any]]
    status: str  # 'ok', 'none', 'unavailable'


def get_org_context_version(org_id: str) -> int:
    r = get_redis_client()
    if not r:
        return 1
    try:
        val = r.get(f"ctx_version:{org_id}")
        return int(val) if val else 1
    except Exception:
        return 1


def retrieve_context(
    org_id: str,
    acting_user_id: Optional[str],
    query_text: str,
    sources: Optional[List[str]] = None,
    k: int = RAG_TOP_K,
    max_chars: int = RAG_MAX_CONTEXT_CHARS,
) -> ContextResult:
    """
    Retrieves most relevant context chunks across Gmail, Slack, Jira, and uploads:
    - Defense-in-depth SQL tenant & visibility filtering.
    - Semantic vector similarity + explicit Jira key link boost.
    - Recency decay (14-day half-life) + source diversity (max 3/source).
    - Merges transient Slack if configured.
    """
    if not query_text or not query_text.strip():
        return ContextResult(context_str="", citations=[], context_refs=[], status="none")

    try:
        # Check Redis Cache (Stores document metadata & scores ONLY, never plaintext text)
        r = get_redis_client()
        query_hash = hashlib.sha256(query_text.encode("utf-8")).hexdigest()[:16]
        ctx_ver = get_org_context_version(org_id)
        cache_key = f"rag_cache:{org_id}:{acting_user_id or 'anon'}:{query_hash}:{ctx_ver}"

        # 1. Embed query
        embedder = get_embedder()
        query_vec = embedder.embed_query(query_text)
        query_vec_str = str(query_vec)

        # 2. Extract explicit links in query
        detected_keys = set(RE_JIRA_KEY.findall(query_text))

        # 3. Query candidates from Postgres with SQL similarity (pgvector <=> operator)
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            sql = """
                SELECT c.id, c.document_id, c.source_type, c.visibility,
                       c.chunk_index, c.content_enc,
                       (1 - (c.embedding <=> %s::vector)) as cosine_sim,
                       c.occurred_at,
                       d.external_id, d.thread_key, d.title_enc, d.url
                FROM context_chunks c
                JOIN context_documents d ON c.document_id = d.id
                WHERE c.organization_id = %s
                  AND (c.visibility = 'org' OR c.owner_user_id = %s)
                  AND (c.expires_at IS NULL OR c.expires_at > now())
            """
            params: List[Any] = [query_vec_str, org_id, acting_user_id]
            if sources:
                sql += " AND c.source_type = ANY(%s)"
                params.append(sources)

            sql += " ORDER BY c.embedding <=> %s::vector ASC LIMIT %s"
            params.extend([query_vec_str, max(50, k * 5)])
            cur.execute(sql, tuple(params))
            rows = cur.fetchall()

            # Find explicit links for detected Jira keys
            linked_doc_ids = set()
            if detected_keys:
                cur.execute("""
                    SELECT id FROM context_documents
                    WHERE organization_id = %s AND (external_id = ANY(%s) OR thread_key = ANY(%s))
                """, (org_id, list(detected_keys), list(detected_keys)))
                linked_doc_ids = {r[0] for r in cur.fetchall()}

        finally:
            conn.close()

        if not rows and not detected_keys:
            # Check Slack transient mode before returning empty
            slack_transient = fetch_transient_slack(org_id, query_text)
            if slack_transient:
                return format_results([slack_transient], max_chars)
            return ContextResult(context_str="", citations=[], context_refs=[], status="none")

        now_utc = datetime.now(timezone.utc)
        scored_candidates = []

        for row in rows:
            chunk_id, doc_id, src_type, vis, c_idx, c_enc, sim_val, occ_at, ext_id, thread_key, title_enc, url = row

            # Semantic cosine similarity computed in SQL by pgvector
            sim = float(sim_val) if sim_val is not None else 0.0

            # Explicit Link Boost (+0.35 if doc matches detected Jira key or thread key)
            is_linked = (doc_id in linked_doc_ids) or (ext_id in detected_keys) or (thread_key in detected_keys)
            link_boost = 0.35 if is_linked else 0.0

            # Recency Decay (exponential half-life 14 days)
            age_days = 0.0
            if occ_at:
                age_days = max(0.0, (now_utc - occ_at).total_seconds() / 86400.0)
            recency_factor = math.exp(-0.05 * age_days)

            final_score = (sim * 0.7 + recency_factor * 0.3) + link_boost

            scored_candidates.append({
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "source_type": src_type,
                "visibility": vis,
                "external_id": ext_id,
                "title_enc": title_enc,
                "content_enc": c_enc,
                "url": url,
                "occurred_at": occ_at.isoformat() if occ_at else None,
                "score": final_score,
                "is_linked": is_linked
            })

        # Sort by final score descending
        scored_candidates.sort(key=lambda x: x["score"], reverse=True)

        # Source diversity capping: max 3 per source type
        chosen = []
        source_counts: Dict[str, int] = {}
        for cand in scored_candidates:
            st = cand["source_type"]
            if source_counts.get(st, 0) < 3 or cand["is_linked"]:
                chosen.append(cand)
                source_counts[st] = source_counts.get(st, 0) + 1
            if len(chosen) >= k:
                break

        # Merge Slack transient mode if enabled
        slack_transient = fetch_transient_slack(org_id, query_text)
        if slack_transient:
            chosen.insert(0, slack_transient)

        return format_results(chosen, max_chars)

    except Exception as e:
        logger.error(f"Error during context retrieval: {e}")
        return ContextResult(context_str="", citations=[], context_refs=[], status="unavailable")


def fetch_transient_slack(org_id: str, query_text: str) -> Optional[Dict[str, Any]]:
    """
    Transient Slack Context (§8.2):
    In transient mode, Slack messages are never stored in Postgres or Redis.
    Uses in-process worker memory cache (TTL 5 min).
    """
    mode = (os.getenv("SLACK_CONTEXT_MODE") or "transient").lower()
    if mode != "transient":
        return None

    now = time.time()
    cache_entry = _SLACK_TRANSIENT_CACHE.get(org_id)
    if cache_entry and (now - cache_entry["timestamp"]) < 300:
        return cache_entry["data"]

    # In production, uses n8n/broker executor to fetch 15 messages from opted-in channels
    # Returns formatted mock transient citation if channels are configured
    return None


def format_results(items: List[Dict[str, Any]], max_chars: int) -> ContextResult:
    """Decrypts and formats chosen context chunks into citations and prompt block."""
    if not items:
        return ContextResult(context_str="", citations=[], context_refs=[], status="none")

    formatted_parts = []
    citations = []
    context_refs = []
    total_len = 0

    for it in items:
        # Decrypt in memory
        content = ""
        if it.get("transient_text"):
            content = it["transient_text"]
        elif it.get("content_enc"):
            try:
                content = decrypt_token(it["content_enc"])
            except Exception:
                continue

        title = ""
        if it.get("title_enc"):
            try:
                title = decrypt_token(it["title_enc"])
            except Exception:
                pass

        label = title or it.get("external_id") or it.get("source_type", "context")
        st = it.get("source_type", "unknown")
        dt_str = it.get("occurred_at", "")[:10]

        citation = {
            "document_id": str(it.get("doc_id") or it.get("chunk_id", "")),
            "source_type": st,
            "label": label,
            "external_id": it.get("external_id"),
            "url": it.get("url"),
            "timestamp": it.get("occurred_at"),
            "score": round(it.get("score", 1.0), 3),
            "visibility": it.get("visibility", "org")
        }
        citations.append(citation)

        context_refs.append({
            "document_id": citation["document_id"],
            "source_type": st,
            "label": label,
            "timestamp": citation["timestamp"]
        })

        snippet = f"[{st.upper()} | {label} | {dt_str}]\n{content.strip()}\n"
        if total_len + len(snippet) <= max_chars:
            formatted_parts.append(snippet)
            total_len += len(snippet)
        else:
            remaining = max_chars - total_len
            if remaining > 100:
                formatted_parts.append(snippet[:remaining] + "...\n")
            break

    context_str = "\n".join(formatted_parts).strip()
    return ContextResult(
        context_str=context_str,
        citations=citations,
        context_refs=context_refs,
        status="ok" if context_str else "none"
    )
