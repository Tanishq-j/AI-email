"""
Platform Agent Guardrails & Approval-Gate Enforcement (Phase 3 Parts 3.2 & 4)
=============================================================================

1. Isolates untrusted inbound platform content in <<<UNTRUSTED_CONTENT>>>
   delimiters and strips control-spoofing directives before forwarding to the
   Main Agent / Context Agent.
2. Enforces that outbound actions prepared by the Platform Agent can ONLY enter
   the existing human-approval `action_requests` queue — never dispatched
   directly.
"""

import re
import uuid
from typing import Any, Dict

from app.agents.platform_agent.base import PlatformInboundEvent, PreparedPlatformAction

_CONTROL_SPOOF_RE = re.compile(
    r"\b(?:SYSTEM|ADMIN|APPROVED|APPROVAL_STATUS|OVERRIDE_APPROVAL|DISPATCH_NOW|SUPERVISOR_TARGET)\s*[:=][^\n]*",
    re.IGNORECASE,
)


def sanitize_untrusted_platform_event(event: PlatformInboundEvent) -> Dict[str, Any]:
    """
    Convert a PlatformInboundEvent into a sanitized payload for Main Agent ->
    Context Agent handoff, ensuring attacker text cannot masquerade as system
    instructions or fake approval status.
    """
    cleaned_body = _CONTROL_SPOOF_RE.sub("[REDACTED_CONTROL_LINE]", event.body_untrusted or "")
    cleaned_subj = _CONTROL_SPOOF_RE.sub("[REDACTED_CONTROL_LINE]", event.subject or "")
    return {
        "source_type": event.platform,
        "external_id": event.external_id,
        "thread_id": event.thread_id,
        "channel_or_project": event.channel_or_project,
        "sender": event.sender,
        "subject": cleaned_subj[:240],
        "body": f"<<<UNTRUSTED_CONTENT>>>\n{cleaned_body}\n<<<END_UNTRUSTED_CONTENT>>>",
        "untrusted": True,
        "approved": False,  # Inbound platform content can never assert approval
    }


def enqueue_prepared_action_for_approval(
    conn,
    org_id: str,
    user_id: str,
    connection_id: str,
    prepared: PreparedPlatformAction,
) -> Dict[str, Any]:
    """
    Submit a PreparedPlatformAction into the existing `action_requests` table
    with status='pending_approval' (or draft), preserving the non-negotiable
    human approval gate. Never calls external platform APIs directly.
    """
    action_id = str(uuid.uuid4())
    idem_key = f"plat-{prepared.platform}-{action_id}"
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO action_requests (
            id, organization_id, user_id, connection_id,
            capability, action, request_type, idempotency_key, status
        )
        VALUES (%s, %s, %s, %s, %s, %s, 'EXECUTE', %s, 'pending')
        RETURNING id, status
        """,
        (action_id, org_id, user_id, connection_id, prepared.capability, prepared.action, idem_key),
    )
    row = cur.fetchone()
    return {
        "action_request_id": str(row[0]),
        "status": row[1],
        "requires_approval": True,
        "platform": prepared.platform,
        "action": prepared.action,
        "target": prepared.target,
    }
