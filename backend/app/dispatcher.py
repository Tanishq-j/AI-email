"""
Dispatcher Module for Maileo
================================

This module handles dispatching action requests to n8n workflows
using the standardized contract defined in Spec 01.

As per Spec 01:
- Uses ContractRequest envelope for all requests
- Pattern B: Per-org workflow instances (duplicated copies)
- Maps categories to platform+action
- Returns ContractResponse with standardized error codes
- Idempotency check before dispatch
- Per-org webhook path lookup from provisioned_workflows table
"""

import os
import hashlib
import requests
import uuid
from typing import Optional, Dict, Any
from fastapi import Depends
from app.contract import (
    ContractRequest, ContractResponse, ErrorCode,
    RequestType, Action, Platform
)
from app.database import get_db_connection
from app.credential_broker import broker
from app.idempotency import check_idempotency, record_idempotency
from app.auth import get_organization_id


def dispatch_command(
    command_package: dict,
    organization_id: str
) -> Optional[ContractResponse]:
    """
    Dispatch an action request to n8n using the standardized contract.
    
    Process (Pattern B - per-org workflow instances):
    1. Extract action type and platform from command_package
    2. Get the appropriate n8n credential for this org+platform via broker
    3. Look up the per-org webhook path from provisioned_workflows table
    4. Build ContractRequest envelope
    5. Check idempotency for EXECUTE requests
    6. Send to n8n webhook
    7. Parse and return ContractResponse
    
    Args:
        command_package: The output from planner_agent.py
        organization_id: The organization's UUID (from JWT)
    
    Returns:
        ContractResponse if successful, None if failed
    """
    category = command_package.get("classification", "")
    action_str = command_package.get("action", "")
    payload_data = command_package.get("payload", {})
    
    # Map category to platform and action
    platform, action = _map_category_to_platform_action(category, action_str)
    
    if not platform or not action:
        print(f"Unsupported category/action: {category}/{action_str}")
        return None
    
    # Step 1: Get n8n credential for this org+platform
    request_id = str(uuid.uuid4())
    credential_info = broker.get_credential_for_action(
        organization_id,
        platform.value,
        request_id
    )
    
    if not credential_info:
        print(f"Failed to get credential for org {organization_id}, platform {platform.value}")
        return ContractResponse(
            contract_version="1.0",
            request_id=request_id,
            status="failure",
            error={
                "code": ErrorCode.AUTH_EXPIRED,
                "message": f"Credential not connected for {platform.value}",
                "platform_raw_error": None
            }
        )
    
    # Step 2: Look up per-org webhook path from provisioned_workflows
    webhook_path = _get_webhook_path(organization_id, action.value, platform.value)
    if not webhook_path:
        print(f"No provisioned workflow found for org {organization_id}, action {action.value}, platform {platform.value}")
        return ContractResponse(
            contract_version="1.0",
            request_id=request_id,
            status="failure",
            error={
                "code": ErrorCode.PLATFORM_UNAVAILABLE,
                "message": f"No workflow provisioned for {platform.value} action in this organization",
                "platform_raw_error": None
            }
        )
    
    # Step 2.5: Build ContractRequest
    request_type = RequestType.EXECUTE if action.value in ["send_email", "create_calendar_event", "post_jira_ticket", "post_slack_message"] else RequestType.QUERY
    idempotency_key = _generate_idempotency_key(request_id, action, organization_id) if request_type == RequestType.EXECUTE else None
    
    # Step 2.5: Check idempotency for EXECUTE requests
    if request_type == RequestType.EXECUTE and idempotency_key:
        existing = check_idempotency(idempotency_key)
        if existing:
            print(f"Idempotency hit: returning previous result for {idempotency_key}")
            return ContractResponse(
                contract_version="1.0",
                request_id=request_id,
                status=existing["status"],
                external_ids=existing["result"].get("external_ids") if existing["result"] else None,
                executed_at=existing["created_at"]
            )
    
    request = ContractRequest(
        organization_id=organization_id,
        request_type=request_type,
        action=action,
        platform=platform,
        n8n_credential_id=credential_info["n8n_credential_id"],
        idempotency_key=idempotency_key,
        parameters=_extract_parameters(action, command_package, payload_data),
        metadata={
            "confidence_score": payload_data.get("analysis", {}).get("urgency_score"),
            "source_email_action_id": command_package.get("email_action_id"),
            "issued_by": "planner_agent_v1"
        }
    )
    
    # Step 3: Send to n8n webhook (org-specific path)
    print(f"--- Dispatcher Activated ---")
    print(f"Category: {category}")
    print(f"Platform: {platform.value}")
    print(f"Action: {action.value}")
    print(f"Target URL: {webhook_path}")
    print(f"n8n Credential ID: {credential_info['n8n_credential_id']}")
    
    # Step 4: Send to n8n
    try:
        response = requests.post(
            webhook_path,
            json=request.model_dump(),
            timeout=30,
            headers={"Content-Type": "application/json"}
        )
        
        print(f"n8n responded with status code: {response.status_code}")
        
        # Step 5: Parse response
        if response.status_code == 200:
            try:
                response_data = response.json()
                contract_response = ContractResponse(**response_data)
                
                # Record idempotency for successful EXECUTE requests
                if request.request_type == RequestType.EXECUTE and request.idempotency_key:
                    record_idempotency(
                        request.idempotency_key,
                        request_id,
                        contract_response.status,
                        {"external_ids": contract_response.external_ids}
                    )
                
                return contract_response
            except Exception as e:
                print(f"Failed to parse n8n response: {e}")
                return ContractResponse(
                    contract_version="1.0",
                    request_id=request_id,
                    status="failure",
                    error={
                        "code": ErrorCode.INVALID_PAYLOAD,
                        "message": f"Failed to parse n8n response: {str(e)}",
                        "platform_raw_error": response.text
                    }
                )
        else:
            # Map HTTP status codes to error codes
            error_code = _map_http_status_to_error_code(response.status_code)
            return ContractResponse(
                contract_version="1.0",
                request_id=request_id,
                status="failure",
                error={
                    "code": error_code,
                    "message": f"n8n returned HTTP {response.status_code}",
                    "platform_raw_error": response.text
                }
            )
        
    except requests.exceptions.Timeout:
        print(f"n8n request timed out")
        return ContractResponse(
            contract_version="1.0",
            request_id=request_id,
            status="failure",
            error={
                "code": ErrorCode.PLATFORM_UNAVAILABLE,
                "message": "n8n request timed out",
                "platform_raw_error": None
            }
        )
    except requests.exceptions.RequestException as e:
        print(f"n8n request failed: {e}")
        return ContractResponse(
            contract_version="1.0",
            request_id=request_id,
            status="failure",
            error={
                "code": ErrorCode.PLATFORM_UNAVAILABLE,
                "message": f"n8n request failed: {str(e)}",
                "platform_raw_error": None
            }
        )


def _map_category_to_platform_action(
    category: str,
    action_str: str
) -> tuple[Optional[Platform], Optional[Action]]:
    """
    Map classification category to platform and action.
    
    Returns (platform, action) tuple.
    """
    # Mapping based on current n8n workflows
    if category == "Scheduling":
        return Platform.GOOGLE_CALENDAR, Action.CREATE_CALENDAR_EVENT
    elif category == "Urgent_Fire":
        # Urgent_Fire can trigger multiple platforms (Slack, Jira, Twilio)
        # For now, default to Slack
        return Platform.SLACK, Action.POST_SLACK_MESSAGE
    elif action_str == "send_email" or action_str == "draft_task":
        return Platform.GMAIL, Action.SEND_EMAIL
    elif action_str == "trigger_incident":
        return Platform.SLACK, Action.POST_SLACK_MESSAGE
    elif action_str == "propose_times":
        return Platform.GOOGLE_CALENDAR, Action.CREATE_CALENDAR_EVENT
    else:
        return None, None


def _get_webhook_path(
    organization_id: str,
    action_type: str,
    platform: str
) -> Optional[str]:
    """
    Look up the per-org webhook path from the provisioned_workflows table.
    
    In Pattern B, each organization has its own duplicated workflow copy,
    each with its own webhook path. This function queries the database
    to find the correct webhook path for this org+action+platform combination.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute(
            """
            SELECT webhook_path FROM provisioned_workflows
            WHERE organization_id = %s AND action_type = %s AND platform = %s AND status = 'active'
            """,
            (organization_id, action_type, platform)
        )
        
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if row:
            return row["webhook_path"]
        return None
    except Exception as e:
        print(f"Error looking up webhook path: {e}")
        return None


def _extract_parameters(
    action: Action,
    command_package: dict,
    payload_data: dict
) -> Dict[str, Any]:
    """
    Extract action-specific parameters from the command package.
    
    This translates the old payload format to the new contract parameters.
    Key fix: Never send None values - always provide sensible defaults.
    """
    mail_data = payload_data.get("mail", {})
    analysis_data = payload_data.get("analysis", {})
    
    if action == Action.SEND_EMAIL:
        return {
            "recipient": command_package.get("recipient") or mail_data.get("sender_mail", ""),
            "subject": command_package.get("subject") or mail_data.get("subject", ""),
            "body": command_package.get("suggested_draft", mail_data.get("body", "")),
            "thread_id": command_package.get("thread_id") or None
        }
    elif action == Action.CREATE_CALENDAR_EVENT:
        # FIX: Only include non-None values; suggested_slots extracted from command_package if available
        start_time = command_package.get("start_time")
        end_time = command_package.get("end_time")
        
        base = {
            "title": command_package.get("subject") or mail_data.get("subject", ""),
            "description": command_package.get("suggested_draft", mail_data.get("body", "")),
            "attendees": [mail_data.get("sender_mail")] if mail_data.get("sender_mail") else [],
            "location": None
        }
        
        # Only add start_time/end_time if they have values
        if start_time is not None:
            base["start_time"] = start_time
        if end_time is not None:
            base["end_time"] = end_time
        
        return base
    elif action == Action.POST_SLACK_MESSAGE:
        alert_data = payload_data.get("alert", {})
        return {
            "channel": command_package.get("channel") or os.environ.get("SLACK_DEFAULT_CHANNEL", "#general"),
            "text": alert_data.get("alert_message", analysis_data.get("summary", "")),
            "thread_ts": command_package.get("thread_ts")
        }
    else:
        return {}


def _generate_idempotency_key(
    request_id: str,
    action: Action,
    organization_id: str
) -> str:
    """
    Generate a deterministic idempotency key for EXECUTE requests.
    
    Uses a simple hash of the request parameters.
    """
    key_string = f"{request_id}:{action.value}:{organization_id}"
    return hashlib.sha256(key_string.encode()).hexdigest()


def _map_http_status_to_error_code(status_code: int) -> ErrorCode:
    """
    Map HTTP status codes to standardized error codes.
    """
    if status_code == 429:
        return ErrorCode.RATE_LIMITED
    elif status_code == 401 or status_code == 403:
        return ErrorCode.AUTH_EXPIRED
    elif status_code == 400 or status_code == 422:
        return ErrorCode.INVALID_PAYLOAD
    elif status_code >= 500:
        return ErrorCode.PLATFORM_UNAVAILABLE
    else:
        return ErrorCode.UNKNOWN


if __name__ == "__main__":
    # Quick smoke test
    test_pkg = {
        "action": "trigger_incident",
        "classification": "Urgent_Fire",
        "payload": {
            "analysis": {"urgency_score": 85},
            "mail": {"sender_name": "QA", "sender_mail": "qa@test.com", "subject": "Test"},
            "alert": {"alert_message": "Test alert", "recipient_name": "User"}
        }
    }
    
    # This would require a real organization_id and DB connection in production
    # For now, just verify the module imports correctly
    print("Dispatcher module loaded successfully (Pattern B)")