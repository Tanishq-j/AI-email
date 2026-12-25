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
)
from app.dispatch.classifiers import (
    classify_google_error,
    ClassifiedError,
)
from app.dispatch.executor import (
    DirectExecutor,
    get_executor,
    ExecutorUnavailableError,
    ExecutorPostSendError,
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
    "classify_google_error",
    "ClassifiedError",
    "DirectExecutor",
    "get_executor",
    "ExecutorUnavailableError",
    "ExecutorPostSendError",
    "DirectUnavailableError",
    "DirectPostSendError",
    "dispatch_action",
]
