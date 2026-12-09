"""
Incoming Email Ingestion Service (Spec 02 §12.3)
=================================================

Extracted pipeline entry function that handles:
1. User profile lookup for the mailbox owner (user_id, organization_id)
2. Invoking the LangGraph intelligence pipeline
3. Persisting to email_actions table with multi-tenant user_id and source_connection_id
4. Command package enrichment
"""

import os
import json
import requests
from typing import Dict, Any, Optional
import psycopg2
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection
from app.graph import graph_app
from app.agent_state import GraphState


def process_incoming_email(
    user_id: str,
    organization_id: str,
    connection_id: Optional[str],
    email_dict: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Process an incoming email through the LangGraph intelligence engine
    under the specified user and organization context.
    """
    email_payload = {
        "sender": email_dict.get("sender_email") or email_dict.get("sender"),
        "receiver": email_dict.get("receiver", "user@corporate.com"),
        "subject": email_dict.get("subject", ""),
        "body": email_dict.get("content") or email_dict.get("body", ""),
        "is_1on1": email_dict.get("is_1on1", False),
        "attachment_analysis": email_dict.get("attachment_analysis", ""),
        "email_received_at": email_dict.get("received_at") or email_dict.get("email_received_at")
    }

    # 1. Fetch user profile for graph context
    user_info = {}
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT name, tone_preference, signature, daily_goal
            FROM user_profiles
            WHERE user_id = %s
            LIMIT 1
        """, (str(user_id),))
        row = cur.fetchone()
        if row:
            user_info = dict(row)
        else:
            # Fallback to org default profile
            cur.execute("""
                SELECT up.name, up.tone_preference, up.signature, up.daily_goal
                FROM user_profiles up
                WHERE up.organization_id = %s
                LIMIT 1
            """, (str(organization_id),))
            fallback_row = cur.fetchone()
            if fallback_row:
                user_info = dict(fallback_row)
    except Exception as e:
        print(f"[Ingestion] Warning fetching user profile: {e}")
    finally:
        conn.close()

    # 2. Invoke LangGraph brain
    initial_state = GraphState(
        email_data=email_payload,
        user_info=user_info,
        classification=None,
        category=None,
        urgency_score=None,
        short_summary=None,
        context=[],
        command_package={}
    )

    print(f"\n[Ingestion] Invoking Graph for user {user_id}...")
    result = graph_app.invoke(initial_state)
    cmd_package = result.get("command_package", {"action": "fallback", "payload": {}})

    # Authoritative urgency
    authoritative_urgency = result.get("urgency_score", 0)
    try:
        authoritative_urgency = int(float(authoritative_urgency))
    except (TypeError, ValueError):
        authoritative_urgency = 0

    dashboard_data = dict(email_dict)
    dashboard_data["classification"] = result.get("category", "FYI_Read")
    dashboard_data["urgency_score"] = authoritative_urgency
    dashboard_data["short_summary"] = result.get("short_summary", "")
    dashboard_data["degraded"] = result.get("degraded", False)
    dashboard_data["llm_provider"] = result.get("llm_provider", "rules")
    dashboard_data["llm_model"] = result.get("llm_model", "deterministic-heuristics")
    dashboard_data["prompt_version"] = result.get("prompt_version", "v1")
    dashboard_data["suggested_draft"] = cmd_package.get("suggested_draft", "")
    dashboard_data["intelligence_reasoning"] = cmd_package.get("intelligence_reasoning", "")
    dashboard_data["analysis"] = cmd_package.get("payload", {}).get("analysis", {})

    if isinstance(dashboard_data["analysis"], dict):
        dashboard_data["analysis"]["urgency_score"] = authoritative_urgency

    received_at_val = email_payload.get("email_received_at")
    if isinstance(received_at_val, str) and received_at_val.strip():
        try:
            from email.utils import parsedate_to_datetime
            received_at_val = parsedate_to_datetime(received_at_val.strip())
        except Exception:
            pass

    # 3. Persist to email_actions table (Idempotent per Spec 03 §5)
    provider_msg_id = email_dict.get("provider_message_id")
    new_row_id = None
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        llm_provider = result.get("llm_provider", "rules")
        llm_model = result.get("llm_model", "deterministic-heuristics")
        prompt_ver = result.get("prompt_version", "v1")
        is_degraded = bool(result.get("degraded", False))
        ctx_refs_json = json.dumps(result.get("context_refs", [])) if result.get("context_refs") else None
        ctx_status = result.get("context_status") or "none"

        if connection_id and provider_msg_id:
            cur.execute("""
                INSERT INTO email_actions (
                    organization_id, user_id, source_connection_id,
                    provider_message_id, payload, email_received_at, processing_status,
                    llm_provider, llm_model, prompt_version, degraded,
                    context_refs, context_status
                ) VALUES (
                    %s, %s, %s,
                    %s, %s, %s, 'done',
                    %s, %s, %s, %s,
                    %s, %s
                )
                ON CONFLICT (source_connection_id, provider_message_id) WHERE source_connection_id IS NOT NULL AND provider_message_id IS NOT NULL
                DO UPDATE SET
                    payload = EXCLUDED.payload,
                    email_received_at = EXCLUDED.email_received_at,
                    processing_status = 'done',
                    processing_error = NULL,
                    llm_provider = EXCLUDED.llm_provider,
                    llm_model = EXCLUDED.llm_model,
                    prompt_version = EXCLUDED.prompt_version,
                    degraded = EXCLUDED.degraded,
                    context_refs = EXCLUDED.context_refs,
                    context_status = EXCLUDED.context_status
                RETURNING id
            """, (
                str(organization_id),
                str(user_id),
                str(connection_id),
                str(provider_msg_id),
                json.dumps(dashboard_data),
                received_at_val,
                llm_provider,
                llm_model,
                prompt_ver,
                is_degraded,
                ctx_refs_json,
                ctx_status
            ))
        else:
            cur.execute("""
                INSERT INTO email_actions (
                    organization_id, user_id, source_connection_id,
                    payload, email_received_at, processing_status,
                    llm_provider, llm_model, prompt_version, degraded,
                    context_refs, context_status
                ) VALUES (
                    %s, %s, %s,
                    %s, %s, 'done',
                    %s, %s, %s, %s,
                    %s, %s
                ) RETURNING id
            """, (
                str(organization_id),
                str(user_id),
                str(connection_id) if connection_id else None,
                json.dumps(dashboard_data),
                received_at_val,
                llm_provider,
                llm_model,
                prompt_ver,
                is_degraded,
                ctx_refs_json,
                ctx_status
            ))
        new_row_id = cur.fetchone()[0]
        if hasattr(conn, "commit"):
            conn.commit()
    finally:
        conn.close()

    if new_row_id is not None:
        cmd_package["email_action_id"] = str(new_row_id)
        if isinstance(cmd_package.get("payload"), dict):
            cmd_package["payload"]["card_id"] = str(new_row_id)
            cmd_package["payload"]["email_action_id"] = str(new_row_id)

    # 4. Spec 02 §20 O2: Twilio escalation path for superadmin only (Spec 02V verification compatibility)
    category = result.get("category", "FYI_Read")
    if category == "Urgent_Fire":
        twilio_flag = (os.getenv("LEGACY_TWILIO_ESCALATION_ENABLED") or "false").lower() in ("true", "1", "yes")
        if not twilio_flag:
            print("[AUDIT] event=twilio_skipped_not_enabled reason=flag_disabled")
        else:
            is_super = False
            user_phone = None
            if user_id:
                try:
                    c2 = get_db_connection()
                    cur2 = c2.cursor(cursor_factory=RealDictCursor)
                    cur2.execute("SELECT is_superadmin FROM users WHERE id = %s", (str(user_id),))
                    urow = cur2.fetchone()
                    if urow and urow.get("is_superadmin"):
                        is_super = True
                        cur2.execute("SELECT phone_number FROM user_profiles WHERE user_id = %s", (str(user_id),))
                        prow = cur2.fetchone()
                        if prow and prow.get("phone_number"):
                            user_phone = prow.get("phone_number")
                        else:
                            user_phone = (os.getenv("LEGACY_TWILIO_TO_NUMBER") or "+1234567890")
                    c2.close()
                except Exception as e:
                    print(f"[AUDIT] event=twilio_error error={e}")

            if is_super and user_phone:
                print(f"[AUDIT] event=twilio_escalation_initiated recipient={user_phone}")
                n8n_base = (os.getenv("N8N_BASE_URL") or "http://localhost:5678")
                twilio_url = os.getenv("LEGACY_TWILIO_WEBHOOK_URL", f"{n8n_base}/webhook/urgent-fire")
                try:
                    requests.post(twilio_url, json={"recipient": user_phone, "payload": dashboard_data}, timeout=3)
                except Exception as ex:
                    print(f"[AUDIT] event=twilio_dispatch_error error={ex}")
            else:
                reason = "not_superadmin" if not is_super else "missing_phone"
                print(f"[AUDIT] event=twilio_skipped_not_enabled reason={reason} user_id={user_id}")

    # Spec 02b §12: Pluggable Multi-Channel Alert Escalation
    urgency_score = result.get("urgency_score", 0)
    if (category == "Urgent_Fire" or (isinstance(urgency_score, (int, float)) and urgency_score >= 70)) and user_id and organization_id:
        try:
            from app.notifications.service import create_alert
            alert_level = "critical" if category == "Urgent_Fire" or urgency_score >= 85 else "high"
            sender_str = email_dict.get("sender") or email_dict.get("from") or "Urgent Email"
            summary_str = result.get("summary") or result.get("draft") or ""
            create_alert(
                org_id=str(organization_id),
                user_id=str(user_id),
                source_type="email_action",
                source_id=str(new_row_id) if new_row_id else "unknown",
                level=alert_level,
                sender_name=str(sender_str),
                summary=str(summary_str)[:200]
            )
            print(f"[AUDIT] event=alert_escalation_initiated level={alert_level} source_id={new_row_id}")
        except Exception as alert_err:
            print(f"[AUDIT] event=alert_creation_failed error={alert_err}")

    return {
        "status": "success",
        "email_action_id": str(new_row_id) if new_row_id else None,
        "command_package": cmd_package
    }
