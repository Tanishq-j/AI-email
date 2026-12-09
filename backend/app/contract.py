"""
Python ↔ n8n Action Contract Schemas
=====================================

This module defines the Pydantic models for the standardized contract
between the Python/LangGraph backend and n8n workflows.

As per Spec 01:
- Two request types: QUERY (read-only) and EXECUTE (write operations)
- Standard envelope with contract_version, request_id, organization_id, etc.
- Idempotency keys for EXECUTE requests
- Standardized error codes for Python's retry logic
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum
import uuid


class RequestType(str, Enum):
    QUERY = "QUERY"
    EXECUTE = "EXECUTE"


class Platform(str, Enum):
    GMAIL = "gmail"
    GOOGLE_CALENDAR = "google_calendar"
    SLACK = "slack"
    JIRA = "jira"
    NOTION = "notion"
    OUTLOOK = "outlook"
    MS_TEAMS = "ms_teams"


class ErrorCode(str, Enum):
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_EXPIRED = "AUTH_EXPIRED"
    INVALID_PAYLOAD = "INVALID_PAYLOAD"
    PLATFORM_UNAVAILABLE = "PLATFORM_UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


class Action(str, Enum):
    # Email actions
    SEND_EMAIL = "send_email"
    
    # Calendar actions
    CREATE_CALENDAR_EVENT = "create_calendar_event"
    QUERY_CALENDAR_FREEBUSY = "query_calendar_freebusy"
    
    # Jira actions
    POST_JIRA_TICKET = "post_jira_ticket"
    
    # Slack actions
    POST_SLACK_MESSAGE = "post_slack_message"
    
    # Notion actions
    CREATE_NOTION_PAGE = "create_notion_page"
    
    # Outlook/Teams actions
    SEND_OUTLOOK_EMAIL = "send_outlook_email"
    POST_TEAMS_MESSAGE = "post_teams_message"


class ContractRequest(BaseModel):
    """
    Standard request envelope from Python to n8n.
    
    All requests follow this structure regardless of action type.
    """
    contract_version: str = "1.0"
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    organization_id: str
    request_type: RequestType
    action: Action
    platform: Platform
    n8n_credential_id: str
    idempotency_key: Optional[str] = None  # Required for EXECUTE requests
    parameters: Dict[str, Any] = Field(default_factory=dict)
    metadata: Optional[Dict[str, Any]] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "contract_version": "1.0",
                "request_id": "550e8400-e29b-41d4-a716-446655440000",
                "organization_id": "5075c6cd-9384-49ae-91e4-839d5a8774dd",
                "request_type": "EXECUTE",
                "action": "send_email",
                "platform": "gmail",
                "n8n_credential_id": "KlQRPN0L4y8jILBn",
                "idempotency_key": "sha256_hash",
                "parameters": {
                    "recipient": "user@example.com",
                    "subject": "Meeting Follow-up",
                    "body": "Hi, here's the summary...",
                    "thread_id": "optional_thread_id"
                },
                "metadata": {
                    "confidence_score": 0.95,
                    "source_email_action_id": 123,
                    "issued_by": "planner_agent_v1"
                }
            }
        }


class ContractResponse(BaseModel):
    """
    Standard response envelope from n8n to Python.
    
    All responses follow this structure regardless of action type.
    """
    contract_version: str = "1.0"
    request_id: str
    status: str  # "success" | "failure" | "partial"
    external_ids: Optional[Dict[str, str]] = None
    error: Optional[Dict[str, str]] = None
    executed_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        json_schema_extra = {
            "example": {
                "contract_version": "1.0",
                "request_id": "550e8400-e29b-41d4-a716-446655440000",
                "status": "success",
                "external_ids": {
                    "google_event_id": "abc123def456",
                    "jira_issue_key": "PROJ-123",
                    "slack_message_ts": "1234567890.123456"
                },
                "error": None,
                "executed_at": "2026-10-30T12:00:00Z"
            }
        }


class ErrorResponse(BaseModel):
    """Error detail structure within ContractResponse."""
    code: ErrorCode
    message: str
    platform_raw_error: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "code": "RATE_LIMITED",
                "message": "Platform returned HTTP 429",
                "platform_raw_error": "{\"error\": \"rate_limit_exceeded\"}"
            }
        }


# Action-specific parameter schemas (for type validation)
class SendEmailParameters(BaseModel):
    recipient: str
    subject: str
    body: str
    thread_id: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = None


class CreateCalendarEventParameters(BaseModel):
    title: str
    description: Optional[str] = None
    start_time: str  # ISO 8601 datetime
    end_time: str  # ISO 8601 datetime
    attendees: Optional[List[str]] = None
    location: Optional[str] = None


class QueryCalendarFreebusyParameters(BaseModel):
    start_time: str  # ISO 8601 datetime
    end_time: str  # ISO 8601 datetime
    attendee_emails: List[str]


class PostJiraTicketParameters(BaseModel):
    project_key: str
    summary: str
    description: str
    issue_type: str = "Task"
    priority: Optional[str] = None


class PostSlackMessageParameters(BaseModel):
    channel: str
    text: str
    thread_ts: Optional[str] = None  # For threaded replies


# Idempotency record schema
class IdempotencyRecord(BaseModel):
    idempotency_key: str
    request_id: str
    status: str
    result: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
