from typing import Any, Dict, List, NotRequired, Optional, TypedDict


class GraphState(TypedDict):
    email_data: dict
    user_info: dict
    classification: Optional[str]
    category: Optional[str]
    urgency_score: Optional[int]
    short_summary: Optional[str]
    context: Optional[list]
    command_package: Optional[dict]
    llm_provider: Optional[str]
    llm_model: Optional[str]
    prompt_version: Optional[str]
    degraded: Optional[bool]
    context_refs: Optional[list]
    context_status: Optional[str]
    # Phase 1 supervisor scaffold fields (optional for existing callers)
    organization_id: NotRequired[Optional[str]]
    user_id: NotRequired[Optional[str]]
    supervisor_target: NotRequired[Optional[str]]
    supervisor_trace: NotRequired[List[str]]
    platform_event: NotRequired[Optional[Dict[str, Any]]]
    platform_prepare_action: NotRequired[Optional[Dict[str, Any]]]
    platform_agent_response: NotRequired[Optional[Dict[str, Any]]]
    context_agent_response: NotRequired[Optional[Dict[str, Any]]]
