"""
Action Catalogue Builders (Spec 02 §11.3)
=========================================

Builds typed HTTP instructions for:
- Gmail: send_email (with MIME formatting, header-injection checks, and base64url encoding)
- Calendar: freebusy_query, create_event (with deterministic event ID generation)
- Slack: post_message
- Jira: create_issue, add_comment (with ADF conversion)
"""

import base64
import hashlib
from email.message import EmailMessage
from typing import Dict, Any, Optional, List
from app.dispatch.models import HttpInstruction
from app.dispatch.adf import text_to_adf


def build_calendar_deterministic_event_id(request_id: str) -> str:
    """
    Generate a deterministic Google Calendar event ID from request_id.
    Alphabet: base32hex (0-9, a-v), lowercase, 26-32 chars.
    """
    digest = hashlib.sha256(request_id.encode("utf-8")).digest()
    b32 = base64.b32hexencode(digest).decode("ascii").lower().rstrip("=")
    return b32[:32]


def build_gmail_send_email(
    request_id: str,
    from_email: str,
    to_email: str,
    subject: str,
    body: str,
    thread_id: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None
) -> HttpInstruction:
    """Build Gmail send_email instruction with MIME encoding and newline safety checks."""
    # Reject header injection
    for val, name in [(subject, "Subject"), (to_email, "To"), (from_email, "From")]:
        if "\r" in val or "\n" in val:
            raise ValueError(f"CRLF header injection detected in {name}")

    msg = EmailMessage()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    if in_reply_to:
        if "\r" in in_reply_to or "\n" in in_reply_to:
            raise ValueError("CRLF detected in In-Reply-To")
        msg["In-Reply-To"] = in_reply_to
    if references:
        if "\r" in references or "\n" in references:
            raise ValueError("CRLF detected in References")
        msg["References"] = references

    msg.set_content(body)

    raw_bytes = msg.as_bytes()
    raw_b64 = base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("=")

    payload: Dict[str, Any] = {"raw": raw_b64}
    if thread_id:
        payload["threadId"] = thread_id

    return HttpInstruction(
        method="POST",
        path="/gmail/v1/users/me/messages/send",
        json=payload
    )


def build_calendar_freebusy(
    time_min: str,
    time_max: str,
    timezone_str: str = "UTC"
) -> HttpInstruction:
    """Build Google Calendar freeBusy query instruction."""
    payload = {
        "timeMin": time_min,
        "timeMax": time_max,
        "timeZone": timezone_str,
        "items": [{"id": "primary"}]
    }
    return HttpInstruction(
        method="POST",
        path="/calendar/v3/freeBusy",
        json=payload
    )


def build_calendar_create_event(
    request_id: str,
    summary: str,
    start_iso: str,
    end_iso: str,
    description: str = "",
    attendees: Optional[List[str]] = None,
    timezone_str: str = "UTC"
) -> HttpInstruction:
    """Build Google Calendar event insert instruction with deterministic ID."""
    event_id = build_calendar_deterministic_event_id(request_id)
    payload: Dict[str, Any] = {
        "id": event_id,
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_iso, "timeZone": timezone_str},
        "end": {"dateTime": end_iso, "timeZone": timezone_str},
    }
    if attendees:
        payload["attendees"] = [{"email": a} for a in attendees]

    return HttpInstruction(
        method="POST",
        path="/calendar/v3/calendars/primary/events",
        query={"sendUpdates": "all"},
        json=payload
    )


def build_slack_post_message(
    channel: str,
    text: str,
    blocks: Optional[List[Dict[str, Any]]] = None,
    thread_ts: Optional[str] = None
) -> HttpInstruction:
    """Build Slack chat.postMessage instruction."""
    payload: Dict[str, Any] = {
        "channel": channel,
        "text": text,
        "unfurl_links": False
    }
    if blocks:
        payload["blocks"] = blocks
    if thread_ts:
        payload["thread_ts"] = thread_ts

    return HttpInstruction(
        method="POST",
        path="/api/chat.postMessage",
        json=payload
    )


def build_jira_create_issue(
    project_key: str,
    summary: str,
    description: str,
    issue_type: str = "Task"
) -> HttpInstruction:
    """Build Jira create issue instruction with ADF description."""
    payload = {
        "fields": {
            "project": {"key": project_key},
            "summary": summary,
            "description": text_to_adf(description),
            "issuetype": {"name": issue_type}
        }
    }
    return HttpInstruction(
        method="POST",
        path="/rest/api/3/issue",
        json=payload
    )


def build_jira_add_comment(
    issue_key: str,
    comment_text: str
) -> HttpInstruction:
    """Build Jira add comment instruction with ADF body."""
    payload = {
        "body": text_to_adf(comment_text)
    }
    return HttpInstruction(
        method="POST",
        path=f"/rest/api/3/issue/{issue_key}/comment",
        json=payload
    )
