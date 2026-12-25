"""
Platform/Integration Agent Graph & Connector Registry (Phase 3)
=============================================================

Owns Slack and Jira connectors, raw platform-fact memory, untrusted-input
sanitization, and approval-gated outbound action preparation. Never classifies
projects/tasks itself (forwards inbound events to Main Agent -> Context Agent)
and never dispatches outbound actions without the approval gate.
"""

import logging
from typing import Any, Dict

from langgraph.graph import END, START, StateGraph

from app.agent_state import GraphState
from app.agents.platform_agent.base import PlatformConnector
from app.agents.platform_agent.guardrails import sanitize_untrusted_platform_event
from app.agents.platform_agent.jira import JiraConnector
from app.agents.platform_agent.memory import store_platform_facts
from app.agents.platform_agent.slack import SlackConnector

logger = logging.getLogger("maileo.agents.platform")

_CONNECTORS: Dict[str, PlatformConnector] = {
    "slack": SlackConnector(),
    "jira": JiraConnector(),
}


def get_connector(platform: str) -> PlatformConnector:
    key = (platform or "").strip().lower()
    if key not in _CONNECTORS:
        raise ValueError(f"Unsupported platform connector: {platform!r}")
    return _CONNECTORS[key]


def platform_agent_node(state: GraphState) -> Dict[str, Any]:
    """
    LangGraph node for the Platform Agent:
    - Inbound: normalizes Slack/Jira payload, stores raw platform facts,
      sanitizes untrusted text, and prepares sanitized `email_data` for
      Main Agent -> Context Agent handoff.
    - Outbound prepare: builds a PreparedPlatformAction (requires_approval=True).
    """
    trace = list(state.get("supervisor_trace") or [])
    trace.append("platform_agent")

    org_id = state.get("organization_id")
    platform_event = state.get("platform_event")
    prepare_req = state.get("platform_prepare_action")

    if platform_event:
        platform_name = str(platform_event.get("platform") or "")
        try:
            connector = get_connector(platform_name)
            event = connector.ingest_event(platform_event.get("payload") or platform_event)
            store_platform_facts(str(org_id) if org_id else None, event)
            sanitized = sanitize_untrusted_platform_event(event)
            logger.info(
                "Platform Agent ingested inbound %s event (external_id=%s); handing off to supervisor/context",
                platform_name,
                event.external_id,
            )
            return {
                "email_data": sanitized,
                "platform_agent_response": {
                    "status": "ingested_for_context_handoff",
                    "agent": "platform_agent",
                    "platform": platform_name,
                    "external_id": event.external_id,
                    "channel_or_project": event.channel_or_project,
                    "approved": False,
                },
                "supervisor_trace": trace,
            }
        except Exception as e:
            logger.warning("Platform Agent degraded to manual review: %s", e)
            return {
                "email_data": {"subject": "", "body": "", "untrusted": True, "approved": False, "source_type": platform_name or "unknown"},
                "platform_agent_response": {
                    "status": "degraded_manual_review",
                    "agent": "platform_agent",
                    "platform": platform_name,
                    "requires_manual_review": True,
                    "approved": False,
                    "error": type(e).__name__,
                },
                "supervisor_trace": trace,
            }

    if prepare_req:
        platform_name = str(prepare_req.get("platform") or "")
        action_name = str(prepare_req.get("action") or "")
        params = dict(prepare_req.get("params") or {})
        connector = get_connector(platform_name)
        prepared = connector.prepare_outbound_action(action_name, params)
        logger.info(
            "Platform Agent prepared outbound %s.%s (requires_approval=%s)",
            platform_name,
            action_name,
            prepared.requires_approval,
        )
        return {
            "platform_agent_response": {
                "status": "prepared_pending_approval",
                "agent": "platform_agent",
                "platform": prepared.platform,
                "capability": prepared.capability,
                "action": prepared.action,
                "target": prepared.target,
                "requires_approval": True,
                "http": prepared.http.model_dump(),
            },
            "supervisor_trace": trace,
        }

    logger.info("Platform Agent invoked (idle/scaffold check)")
    return {
        "platform_agent_response": {
            "status": "stub",
            "agent": "platform_agent",
            "connectors": sorted(_CONNECTORS.keys()),
        },
        "supervisor_trace": trace,
    }


_builder = StateGraph(GraphState)
_builder.add_node("platform_agent_node", platform_agent_node)
_builder.add_edge(START, "platform_agent_node")
_builder.add_edge("platform_agent_node", END)

platform_agent_graph = _builder.compile()
