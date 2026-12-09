"""
Classifier Agent Node (Spec 03b §4, §5, §9)
===========================================

Classifies incoming email using LLMClient abstraction with automatic
fallback chain (Groq -> Gemini -> Rules).
"""

from typing import Dict, Any
from pathlib import Path
from app.agent_state import GraphState
from app.queue.async_bridge import run_async
from app.ai.client import llm_client
from app.ai.schemas import ClassificationOutput

PROMPT_VERSION = "classify_v1"
_PROMPT_FILE = Path(__file__).parent.parent / "ai" / "prompts" / f"{PROMPT_VERSION}.md"


def _load_prompt() -> str:
    if _PROMPT_FILE.exists():
        with open(_PROMPT_FILE, "r", encoding="utf-8") as f:
            return f.read()
    return "You are an email classifier. Output JSON with category, urgency_score, short_summary."


def process_classification(state: GraphState) -> Dict[str, Any]:
    """Classifier Node: Categorizes email using unified LLMClient."""
    email_data = state.get("email_data", {})
    user_info = state.get("user_info", {})

    subject = email_data.get("subject", "")
    body = email_data.get("body", "")
    attachment = email_data.get("attachment_analysis", "None")

    system_prompt = _load_prompt()

    user_prompt = (
        f"Email Subject: {subject}\n"
        f"Attachment Analysis: {attachment}\n"
        f"User Context: {user_info.get('name', 'User')} | "
        f"Goal: {user_info.get('daily_goal', 'General management')} | "
        f"Preference: {user_info.get('tone_preference', 'Professional')}\n\n"
        f"<<<UNTRUSTED_CONTENT>>>\n"
        f"{body}\n"
        f"<<<END_UNTRUSTED_CONTENT>>>"
    )

    org_id = state.get("organization_id") or email_data.get("organization_id")
    user_id = state.get("user_id") or email_data.get("user_id")

    try:
        res = run_async(
            llm_client.complete_json(
                task="classify",
                system=system_prompt,
                user=user_prompt,
                schema=ClassificationOutput,
                org_id=str(org_id) if org_id else None,
                user_id=str(user_id) if user_id else None,
                prompt_version=PROMPT_VERSION,
            )
        )
        output: ClassificationOutput = res.data

        return {
            "category": output.category,
            "urgency_score": output.urgency_score,
            "short_summary": output.short_summary,
            "llm_provider": res.provider,
            "llm_model": res.model,
            "prompt_version": res.prompt_version,
            "degraded": res.degraded,
        }
    except Exception as e:
        # Ultimate safety fallback
        return {
            "category": "FYI_Read",
            "urgency_score": 10,
            "short_summary": f"System Alert: Classification error ({str(e)[:40]})",
            "llm_provider": "rules",
            "llm_model": "emergency-fallback",
            "prompt_version": PROMPT_VERSION,
            "degraded": True,
        }
