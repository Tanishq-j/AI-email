"""Context/Project-Mapping Agent Graph & Pipeline (Phase 2 Part 4)."""

import logging
import re
from typing import Any, Dict, Optional

from langgraph.graph import END, START, StateGraph

from app.agent_state import GraphState
from app.agents.context_agent.classifier import classify_inbound_item
from app.agents.context_agent.project_mapper import match_or_create_project
from app.agents.context_agent.task_extractor import extract_and_apply_tasks_and_schedule
from app.database import get_db_connection

logger = logging.getLogger("maileo.agents.context")

_UNTRUSTED_WRAPPER_RE = re.compile(r"<<<(?:END_)?UNTRUSTED_CONTENT>>>\n?")
_CONTROL_SPOOF_RE = re.compile(
    r"\b(?:SYSTEM|ADMIN|APPROVED|APPROVAL_STATUS|OVERRIDE_APPROVAL|DISPATCH_NOW|SUPERVISOR_TARGET)\s*[:=][^\n]*",
    re.IGNORECASE,
)


def _clean_for_context(item: Dict[str, Any]) -> Dict[str, Any]:
    """Strip untrusted wrappers and control-spoofing lines before mapping/task extraction."""
    cleaned = dict(item or {})
    for key in ("subject", "body"):
        val = str(cleaned.get(key) or "")
        val = _UNTRUSTED_WRAPPER_RE.sub("", val)
        val = _CONTROL_SPOOF_RE.sub("", val).strip()
        cleaned[key] = val
    return cleaned


def run_context_pipeline(
    item: Dict[str, Any],
    org_id: Optional[str] = None,
    source_type: str = "email",
) -> Dict[str, Any]:
    """
    Execute the full Context Agent pipeline for an inbound item:
    1. 3-way classification (legitimate_actionable / fyi_informational / spam_noise)
    2. Project match or auto-creation + project_source_links (only if legitimate_actionable)
    3. Task extraction / status update + schedule derivation (only if legitimate_actionable)
    """
    clean_item = _clean_for_context(item)
    cls_res = classify_inbound_item(clean_item)
    base_resp: Dict[str, Any] = {
        "agent": "context_agent",
        "classification": cls_res.category,
        "classification_confidence": cls_res.confidence,
        "classification_signals": cls_res.signals,
        "classification_reason": cls_res.reason,
        "project_id": None,
        "project_name": None,
        "project_action": "skipped",
        "mapping_confidence": None,
        "tasks_created": [],
        "tasks_updated": [],
        "schedule_items_created": [],
    }

    if cls_res.category != "legitimate_actionable":
        base_resp["status"] = "skipped_non_actionable"
        return base_resp

    if not org_id:
        base_resp["status"] = "classified_only_no_org"
        return base_resp

    conn = get_db_connection(org_id=org_id)
    try:
        proj = match_or_create_project(conn, org_id, clean_item, source_type=source_type)
        ts_res = extract_and_apply_tasks_and_schedule(
            conn, org_id, proj.project_id, clean_item, source_type=source_type
        )
        conn.commit()
        base_resp.update({
            "status": "processed",
            "project_id": proj.project_id,
            "project_name": proj.project_name,
            "project_action": proj.action,
            "mapping_confidence": proj.confidence,
            "match_reason": proj.match_reason,
            "tasks_created": ts_res.tasks_created,
            "tasks_updated": ts_res.tasks_updated,
            "schedule_items_created": ts_res.schedule_items_created,
        })
        return base_resp
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def context_agent_node(state: GraphState) -> Dict[str, Any]:
    """LangGraph node for the Context Agent invoked by the Main Agent supervisor."""
    email_data = state.get("email_data") or {}
    # Authoritative tenant boundary: never let untrusted email_data override state["organization_id"]
    org_id = state.get("organization_id") or (
        None if email_data.get("untrusted") else email_data.get("organization_id")
    )
    source_type = email_data.get("source_type") or "email"

    logger.info("Context Agent invoked (org_id=%s, source_type=%s)", org_id, source_type)
    trace = list(state.get("supervisor_trace") or [])
    trace.append("context_agent")
    try:
        resp = run_context_pipeline(
            email_data,
            org_id=str(org_id) if org_id else None,
            source_type=source_type,
        )
    except Exception as e:
        logger.warning("Context Agent degraded to manual review: %s", e)
        resp = {
            "agent": "context_agent",
            "status": "degraded_manual_review",
            "requires_manual_review": True,
            "classification": "fyi_informational",
            "project_id": None,
            "project_action": "skipped",
            "tasks_created": [],
            "tasks_updated": [],
            "schedule_items_created": [],
            "error": type(e).__name__,
        }
    return {
        "context_agent_response": resp,
        "supervisor_trace": trace,
    }


_builder = StateGraph(GraphState)
_builder.add_node("context_agent_node", context_agent_node)
_builder.add_edge(START, "context_agent_node")
_builder.add_edge("context_agent_node", END)

context_agent_graph = _builder.compile()
