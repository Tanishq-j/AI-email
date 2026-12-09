"""
Planner Agent Node (Spec 03b §4, §5, §9)
========================================

Generates the automation command package using LLMClient with automatic
fallback chain. Strictly enforces the degraded safety policy (§5.3).
"""

from typing import Dict, Any
from pathlib import Path
import json
import uuid
from app.agent_state import GraphState
from app.queue.async_bridge import run_async
from app.ai.client import llm_client
from app.ai.schemas import PlannerOutput

PROMPT_VERSION = "plan_v1"
_PROMPT_FILE = Path(__file__).parent.parent / "ai" / "prompts" / f"{PROMPT_VERSION}.md"


def _load_prompt() -> str:
    if _PROMPT_FILE.exists():
        with open(_PROMPT_FILE, "r", encoding="utf-8") as f:
            return f.read()
    return "You are an action planner. Output JSON with action, status, suggested_draft, intelligence_reasoning."


def process_planner(state: GraphState) -> Dict[str, Any]:
    """Planner Node: Generates command package using unified LLMClient."""
    category = state.get("category", "FYI_Read")
    classifier_urgency = int(state.get("urgency_score") or 10)
    short_summary = state.get("short_summary", "Email received.")
    email_data = state.get("email_data", {})
    user_info = state.get("user_info", {})
    context = state.get("context", [])
    classifier_degraded = bool(state.get("degraded", False))

    action_hint_map = {
        "Urgent_Fire":      "trigger_incident",
        "Scheduling":       "propose_times",
        "Action_Required":  "draft_task",
        "FYI_Read":         "archive_or_notify",
        "Cold_Outreach":    "spam_filter",
    }
    action_hint = action_hint_map.get(category, "archive_or_notify")

    system_prompt = _load_prompt()

    user_prompt = (
        f"Category: {category} (Hint: {action_hint})\n"
        f"Urgency Score: {classifier_urgency}\n"
        f"Summary: {short_summary}\n"
        f"User Tone: {user_info.get('tone_preference', 'Professional')}\n"
        f"User Signature: {user_info.get('signature', '')}\n\n"
        f"<<<UNTRUSTED_RETRIEVED_CONTEXT>>>\n"
        f"{json.dumps(context)}\n"
        f"<<<END_UNTRUSTED_RETRIEVED_CONTEXT>>>\n\n"
        f"<<<UNTRUSTED_CONTENT>>>\n"
        f"Subject: {email_data.get('subject', '')}\n"
        f"Body: {email_data.get('body', '')}\n"
        f"<<<END_UNTRUSTED_CONTENT>>>"
    )

    org_id = state.get("organization_id") or email_data.get("organization_id")
    user_id = state.get("user_id") or email_data.get("user_id")

    res = run_async(
        llm_client.complete_json(
            task="plan",
            system=system_prompt,
            user=user_prompt,
            schema=PlannerOutput,
            org_id=str(org_id) if org_id else None,
            user_id=str(user_id) if user_id else None,
            prompt_version=PROMPT_VERSION,
        )
    )

    output: PlannerOutput = res.data
    is_degraded = classifier_degraded or res.degraded

    # ── Degraded Safety Policy (§5.3) ──────────────────────────────────────────
    # A degraded decision may raise alerts, but MUST NEVER auto-send outbound
    # email or auto-create calendar event. It requires human review.
    chosen_action = output.action
    chosen_status = output.status

    if is_degraded:
        # Prevent any auto-dispatching actions
        if chosen_action in ("send_email", "create_event"):
            chosen_action = "archive_or_notify"
        chosen_status = "pending"  # Always pending for human review

    mail_id = email_data.get("id") or f"msg_{uuid.uuid4().hex[:12]}"
    command_package = {
        "action": chosen_action,
        "status": chosen_status,
        "suggested_draft": output.suggested_draft,
        "intelligence_reasoning": output.intelligence_reasoning or f"Action chosen for category: {category}",
        "payload": {
            "summary": short_summary,
            "card_id": f"card_{uuid.uuid4().hex[:12]}",
            "analysis": {
                "entities": {
                    "issue_type": category,
                    "affected_system": "General",
                    "routing": "Admin",
                    "error_code": "N/A"
                },
                "urgency_score": classifier_urgency,
                "summary": short_summary
            },
            "mail": {
                "id": mail_id,
                "body": email_data.get("body", ""),
                "sender_name": email_data.get("sender", "Unknown"),
                "sender_mail": email_data.get("sender", "unknown@external.com"),
                "subject": email_data.get("subject", "")
            },
            "alert": {
                "alert_message": short_summary,
                "recipient_name": user_info.get("name", "User")
            },
            "draft_message": {"id": f"draft_{uuid.uuid4().hex[:12]}"},
            "event": {"id": f"event_{uuid.uuid4().hex[:12]}"},
            "jira": {"id": "INC-101", "ticket_link": "#"}
        }
    }

    return {
        "command_package": command_package,
        "degraded": is_degraded,
        "llm_provider": res.provider,
        "llm_model": res.model,
        "prompt_version": res.prompt_version,
        "context_refs": state.get("context_refs", []),
        "context_status": state.get("context_status", "none"),
    }
