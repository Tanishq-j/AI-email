"""
Project Entity Logic: Auto-Creation, Existing-Project Matching & Source Linking
(Phase 2 Part 2)
"""

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from psycopg2.extras import RealDictCursor

from app.context.embedder import HostedEmbedder, cosine_similarity, get_embedder

_SUBJECT_PREFIX_RE = re.compile(r"^(?:(?:re|fwd|fw|urgent|fyi|action required)\s*:\s*)+", re.IGNORECASE)
_JIRA_KEY_RE = re.compile(r"\b[A-Z]{2,10}-\d+\b")
_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "please",
    "could", "would", "need", "into", "about", "have", "been", "are", "was",
    "will", "can", "let", "before", "after", "today", "tomorrow", "friday",
}

SEMANTIC_MATCH_THRESHOLD = 0.75
TOKEN_MATCH_THRESHOLD = 0.30


@dataclass
class ProjectMatchResult:
    project_id: str
    project_name: str
    action: str  # "matched" | "created"
    confidence: float
    match_reason: str


def _normalize_subject(subject: str) -> str:
    cleaned = _SUBJECT_PREFIX_RE.sub("", (subject or "").strip())
    return cleaned.strip(" -:") or "Untitled Project"


def _derive_project_name(subject: str) -> str:
    cleaned = _normalize_subject(subject)
    # If "Project Name: specific issue", use the project prefix before ":"
    if ":" in cleaned:
        prefix = cleaned.split(":", 1)[0].strip()
        if len(prefix) >= 4:
            return prefix[:120]
    # Strip trailing "- JIRA-123"
    cleaned = re.sub(r"\s*-\s*[A-Z]{2,10}-\d+\s*$", "", cleaned).strip()
    return (cleaned or "Untitled Project")[:120]


def _token_set(text: str) -> set:
    return {w for w in _WORD_RE.findall((text or "").lower()) if w not in _STOPWORDS}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def match_or_create_project(
    conn,
    org_id: str,
    item: Dict[str, Any],
    source_type: str = "email",
) -> ProjectMatchResult:
    """
    Match an inbound legitimate/actionable item to an existing active project
    or auto-create a new project, then record a row in project_source_links.
    """
    subject = str(item.get("subject") or "").strip()
    body = str(item.get("body") or "").strip()
    sender = str(item.get("sender") or "").strip()
    thread_id = item.get("thread_id")
    external_id = item.get("message_id") or item.get("external_id") or item.get("id")
    jira_keys = set(_JIRA_KEY_RE.findall(f"{subject} {body}"))

    cur = conn.cursor(cursor_factory=RealDictCursor)

    # 1. Explicit signal match via existing project_source_links (thread_id or Jira key)
    if thread_id or jira_keys:
        cur.execute(
            """
            SELECT p.id, p.name, psl.source_reference
              FROM project_source_links psl
              JOIN projects p ON p.id = psl.project_id
             WHERE psl.organization_id = %s
               AND p.status = 'active'
            """,
            (org_id,),
        )
        for row in cur.fetchall():
            ref = row["source_reference"] or {}
            if thread_id and ref.get("thread_id") == thread_id:
                return _link_and_return(
                    cur, org_id, str(row["id"]), row["name"],
                    "matched", 0.96, "explicit_thread_id",
                    source_type, external_id, thread_id, subject, sender, jira_keys,
                )
            ref_keys = set(ref.get("jira_keys") or [])
            if jira_keys and (jira_keys & ref_keys):
                return _link_and_return(
                    cur, org_id, str(row["id"]), row["name"],
                    "matched", 0.95, "explicit_jira_key",
                    source_type, external_id, thread_id, subject, sender, jira_keys,
                )

    # 2. Active project lookup: normalized name containment + semantic/token similarity
    cur.execute(
        """
        SELECT id, name, description
          FROM projects
         WHERE organization_id = %s AND status = 'active'
         ORDER BY created_at ASC
        """,
        (org_id,),
    )
    existing_projects = cur.fetchall()

    norm_subj = _normalize_subject(subject).lower()
    combined_lower = f"{subject} {body}".lower()

    # 2a. Exact/normalized project name match
    for proj in existing_projects:
        pname = (proj["name"] or "").strip()
        pname_lower = pname.lower()
        if len(pname_lower) >= 4 and (
            pname_lower in norm_subj or pname_lower in combined_lower
        ):
            return _link_and_return(
                cur, org_id, str(proj["id"]), pname,
                "matched", 0.92, "project_name_match",
                source_type, external_id, thread_id, subject, sender, jira_keys,
            )

    # 2b. Semantic similarity (FastEmbedder) or token Jaccard fallback (when HostedEmbedder active)
    if existing_projects:
        query_text = f"{_normalize_subject(subject)}\n{body[:600]}"
        embedder = get_embedder()
        use_embeddings = not isinstance(embedder, HostedEmbedder)

        best_proj = None
        best_score = 0.0

        if use_embeddings:
            q_vec = embedder.embed_query(query_text)
            proj_texts = [f"{p['name']} {p.get('description') or ''}" for p in existing_projects]
            p_vecs = embedder.embed_documents(proj_texts)
            for proj, p_vec in zip(existing_projects, p_vecs):
                score = cosine_similarity(q_vec, p_vec)
                if score > best_score:
                    best_score = score
                    best_proj = proj
            if best_proj is not None and best_score >= SEMANTIC_MATCH_THRESHOLD:
                return _link_and_return(
                    cur, org_id, str(best_proj["id"]), best_proj["name"],
                    "matched", round(best_score, 3), "semantic_similarity",
                    source_type, external_id, thread_id, subject, sender, jira_keys,
                )
        else:
            q_tokens = _token_set(query_text)
            for proj in existing_projects:
                p_tokens = _token_set(f"{proj['name']} {proj.get('description') or ''}")
                score = _jaccard(q_tokens, p_tokens)
                if score > best_score:
                    best_score = score
                    best_proj = proj
            if best_proj is not None and best_score >= TOKEN_MATCH_THRESHOLD:
                return _link_and_return(
                    cur, org_id, str(best_proj["id"]), best_proj["name"],
                    "matched", round(min(0.89, 0.55 + best_score), 3), "token_similarity",
                    source_type, external_id, thread_id, subject, sender, jira_keys,
                )

    # 3. Auto-create a new project
    proj_name = _derive_project_name(subject)
    proj_desc = (body or subject or proj_name).strip()[:240]
    cur.execute(
        """
        INSERT INTO projects (organization_id, name, description, status, created_by, creation_source)
        VALUES (%s, %s, %s, 'active', NULL, 'auto')
        RETURNING id
        """,
        (org_id, proj_name, proj_desc),
    )
    new_proj_id = str(cur.fetchone()["id"])

    return _link_and_return(
        cur, org_id, new_proj_id, proj_name,
        "created", 1.0, "auto_created_new_project",
        source_type, external_id, thread_id, subject, sender, jira_keys,
    )


def _link_and_return(
    cur,
    org_id: str,
    project_id: str,
    project_name: str,
    action: str,
    confidence: float,
    match_reason: str,
    source_type: str,
    external_id: Any,
    thread_id: Any,
    subject: str,
    sender: str,
    jira_keys: set,
) -> ProjectMatchResult:
    source_ref = {
        "external_id": str(external_id) if external_id is not None else None,
        "thread_id": str(thread_id) if thread_id is not None else None,
        "subject": subject[:160],
        "sender": sender[:120],
        "jira_keys": sorted(jira_keys),
    }
    cur.execute(
        """
        INSERT INTO project_source_links (
            organization_id, project_id, source_type, source_reference, mapping_confidence
        )
        VALUES (%s, %s, %s, %s::jsonb, %s)
        """,
        (org_id, project_id, source_type, json.dumps(source_ref), round(float(confidence), 3)),
    )
    return ProjectMatchResult(
        project_id=project_id,
        project_name=project_name,
        action=action,
        confidence=round(float(confidence), 3),
        match_reason=match_reason,
    )
