"""
Dispatch package for Maileo (Spec 02)
"""
from app.dispatch.models import (
    HttpInstruction,
    ExecutorRequest,
    RawPlatformResponse,
    ActionExecutor,
)
from app.dispatch.adf import text_to_adf
from app.dispatch.builders import (
    build_gmail_send_email,
    build_calendar_freebusy,
    build_calendar_create_event,
    build_calendar_deterministic_event_id,
    build_slack_post_message,
    build_jira_create_issue,
    build_jira_add_comment,
)
from app.dispatch.classifiers import (
    classify_google_error,
    classify_slack_error,
    classify_jira_error,
    ClassifiedError,
)
from app.dispatch.executor import (
    N8nExecutor,
    DirectExecutor,
    get_executor,
    ExecutorUnavailableError,
    ExecutorPostSendError,
    N8nUnavailableError,
    N8nPostSendError,
    DirectUnavailableError,
    DirectPostSendError,
)
from app.dispatch.dispatcher import dispatch_action

__all__ = [
    "HttpInstruction",
    "ExecutorRequest",
    "RawPlatformResponse",
    "ActionExecutor",
    "text_to_adf",
    "build_gmail_send_email",
    "build_calendar_freebusy",
    "build_calendar_create_event",
    "build_calendar_deterministic_event_id",
    "build_slack_post_message",
    "build_jira_create_issue",
    "build_jira_add_comment",
    "classify_google_error",
    "classify_slack_error",
    "classify_jira_error",
    "ClassifiedError",
    "N8nExecutor",
    "DirectExecutor",
    "get_executor",
    "ExecutorUnavailableError",
    "ExecutorPostSendError",
    "N8nUnavailableError",
    "N8nPostSendError",
    "DirectUnavailableError",
    "DirectPostSendError",
    "dispatch_action",
]
