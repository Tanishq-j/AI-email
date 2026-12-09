"""
Researcher Agent Node (Spec 04 §9.10)
=====================================

Performs unified RAG context retrieval across Gmail, Slack, Jira, and uploads
using app.context.retrieval.retrieve_context.
"""

from typing import Dict, Any
from app.agent_state import GraphState
from app.context.retrieval import retrieve_context


def process_research(state: GraphState) -> Dict[str, Any]:
    """Researcher Node: Fetches cross-source context using unified retrieval."""
    category = state.get("category", "")
    email_data = state.get("email_data", {})
    org_id = state.get("organization_id") or email_data.get("organization_id")
    user_id = state.get("user_id") or email_data.get("user_id")

    # Only research for classifications that benefit from external context
    if category not in ["Scheduling", "Action_Required", "Urgent_Fire"]:
        return {
            "context": [],
            "context_refs": [],
            "context_status": "none"
        }

    search_query = f"{email_data.get('subject', '')} {email_data.get('body', '')}".strip()
    if not search_query:
        return {
            "context": [],
            "context_refs": [],
            "context_status": "none"
        }

    try:
        res = retrieve_context(
            org_id=str(org_id) if org_id else "",
            acting_user_id=str(user_id) if user_id else None,
            query_text=search_query,
            k=6
        )

        return {
            "context": [res.context_str] if res.context_str else [],
            "context_refs": res.context_refs,
            "context_status": res.status,
            "context_citations": res.citations
        }

    except Exception as e:
        return {
            "context": [],
            "context_refs": [],
            "context_status": "unavailable"
        }
