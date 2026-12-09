"""
Pydantic Schemas for Structured AI Outputs (Spec 03b §4, §9)
============================================================
"""

from typing import Literal
from pydantic import BaseModel, Field


class ClassificationOutput(BaseModel):
    category: Literal["Urgent_Fire", "Scheduling", "Action_Required", "FYI_Read", "Cold_Outreach"]
    urgency_score: int = Field(ge=0, le=100)
    short_summary: str


class PlannerOutput(BaseModel):
    action: Literal["trigger_incident", "propose_times", "draft_task", "archive_or_notify", "spam_filter"]
    status: Literal["pending", "escalated"]
    suggested_draft: str = ""
    intelligence_reasoning: str = ""
