"""
Action Contract v1.1 Models & Protocol (Spec 02 §11.1, §11.2)
=============================================================

Defines:
- ActionExecutor Protocol
- ExecutorRequest and RawPlatformResponse
- Contract v1.1 Wire Request Format
"""

from typing import Protocol, Dict, Any, Optional, Union
from pydantic import BaseModel, Field


class HttpInstruction(BaseModel):
    method: str
    path: str
    query: Dict[str, Any] = Field(default_factory=dict)
    json: Optional[Dict[str, Any]] = None


class ExecutorRequest(BaseModel):
    contract_version: str = "1.1"
    request_id: str
    organization_id: str
    connection_id: str
    capability: str
    action: str
    http: HttpInstruction
    demo_session_id: Optional[str] = None


class RawPlatformResponse(BaseModel):
    contract_version: str = "1.1"
    request_id: str
    platform_status: int
    platform_headers: Dict[str, Any] = Field(default_factory=dict)
    platform_body: Any = None


class ActionExecutor(Protocol):
    """Protocol for action execution to ensure a clean seam."""
    async def execute(self, req: ExecutorRequest, webhook_path: str) -> RawPlatformResponse:
        ...
