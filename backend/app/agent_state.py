from typing import TypedDict, Optional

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
