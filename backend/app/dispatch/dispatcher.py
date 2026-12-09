"""
Action Dispatcher & Lifecycle Orchestrator (Spec 02 §11.4, §11.5)
=================================================================

Single source of truth for:
- Idempotent action execution
- Action state machine in action_requests table
- Outcome certainty rules (outcome_unknown vs retryable)
- Bounded retries and error classification
"""

import os
import uuid
import json
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection
from app.connections.resolver import resolve_connection
from app.broker.token_broker import (
    get_valid_access_token,
    ensure_n8n_credential_synced,
    load_connection,
    mark_needs_reconnect,
    CredentialNotUsable,
    CredentialRefreshFailed,
)
from app.n8n.client import ensure_executor_workflow
from app.dispatch.models import (
    ExecutorRequest,
    RawPlatformResponse,
    HttpInstruction,
    ActionExecutor,
)
from app.dispatch.executor import (
    N8nExecutor,
    DirectExecutor,
    get_executor,
    ExecutorUnavailableError,
    ExecutorPostSendError,
    N8nUnavailableError,
    N8nPostSendError,
    N8nMisconfiguredError,
    DirectUnavailableError,
    DirectPostSendError,
)
from app.dispatch.classifiers import (
    classify_google_error,
    classify_slack_error,
    classify_jira_error,
    ClassifiedError,
)


async def dispatch_action(
    organization_id: str,
    acting_user_id: str,
    capability: str,
    action: str,
    request_type: str,
    idempotency_key: str,
    http_instruction: HttpInstruction,
    source_email_action_id: Optional[str] = None,
    executor: Optional[ActionExecutor] = None,
    max_attempts: int = 3,
    max_duration_seconds: int = 60,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Dispatch an action request adhering to Spec 02 §11.4 contract and lifecycle.
    """
    exec_client = executor or N8nExecutor()
    req_id = request_id or str(uuid.uuid4())
    start_time = datetime.now(timezone.utc)

    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)

        # ── Step 1: Idempotency registration ─────────────────────────────────
        if request_id:
            cur.execute("SELECT * FROM action_requests WHERE id = %s", (req_id,))
            existing = cur.fetchone()
            if existing and existing["status"] == "succeeded":
                return {"status": "succeeded", "request_id": req_id, "external_ids": existing.get("external_ids")}
            elif existing and existing["status"] == "outcome_unknown":
                return {"status": "outcome_unknown", "request_id": req_id}
        elif request_type == "EXECUTE":
            cur.execute("""
                INSERT INTO action_requests (
                    id, organization_id, user_id, capability, action,
                    request_type, idempotency_key, source_email_action_id,
                    status, created_at
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    'pending', now()
                )
                ON CONFLICT (organization_id, idempotency_key) WHERE request_type = 'EXECUTE'
                DO NOTHING
                RETURNING id
            """, (
                req_id, organization_id, acting_user_id, capability, action,
                request_type, idempotency_key, source_email_action_id
            ))
            inserted = cur.fetchone()

            if not inserted:
                # Conflict on idempotency key: fetch existing row
                cur.execute("""
                    SELECT * FROM action_requests
                    WHERE organization_id = %s AND idempotency_key = %s AND request_type = 'EXECUTE'
                """, (organization_id, idempotency_key))
                existing = cur.fetchone()

                st = existing["status"]
                if st == "succeeded":
                    return {"status": "succeeded", "request_id": str(existing["id"]), "external_ids": existing.get("external_ids")}
                elif st in ("pending", "dispatched"):
                    return {"status": "in_progress", "request_id": str(existing["id"])}
                elif st == "outcome_unknown":
                    # Critical: Never auto re-dispatch outcome_unknown
                    return {"status": "outcome_unknown", "request_id": str(existing["id"])}
                else:
                    # failed or blocked: allow retry
                    req_id = str(existing["id"])
                    cur.execute("""
                        UPDATE action_requests
                        SET attempt_count = attempt_count + 1, status = 'pending', error_code = NULL, error_detail = NULL
                        WHERE id = %s
                    """, (req_id,))
                    db_conn.commit()
        else:
            # QUERY: insert record without conflict constraint
            cur.execute("""
                INSERT INTO action_requests (
                    id, organization_id, user_id, capability, action,
                    request_type, idempotency_key, source_email_action_id,
                    status, created_at
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    'pending', now()
                )
            """, (
                req_id, organization_id, acting_user_id, capability, action,
                request_type, idempotency_key, source_email_action_id
            ))

        db_conn.commit()

        # ── Step 2: Connection Resolution ────────────────────────────────────
        conn_dict = resolve_connection(organization_id, acting_user_id, capability, db_conn=db_conn)
        if not conn_dict or conn_dict.get("status") != "active":
            cur.execute("""
                UPDATE action_requests
                SET status = 'blocked', error_code = 'CREDENTIAL_NOT_CONNECTED',
                    error_detail = 'No active connection found for capability', completed_at = now()
                WHERE id = %s
            """, (req_id,))
            db_conn.commit()
            return {"status": "blocked", "error_code": "CREDENTIAL_NOT_CONNECTED", "request_id": req_id}

        conn_id = str(conn_dict["id"])
        platform = conn_dict["platform"]

        # Link connection_id to action_request
        cur.execute("UPDATE action_requests SET connection_id = %s WHERE id = %s", (conn_id, req_id))
        db_conn.commit()

        exec_client = executor or get_executor()
        is_direct = isinstance(exec_client, DirectExecutor)

        # ── Step 3: Token Broker & Sync ──────────────────────────────────────
        try:
            token = await get_valid_access_token(conn_id)
            if not is_direct:
                ensure_n8n_credential_synced(conn_dict, token, db_conn=db_conn)
        except CredentialNotUsable as e:
            cur.execute("""
                UPDATE action_requests
                SET status = 'blocked', error_code = 'CREDENTIAL_NOT_CONNECTED',
                    error_detail = %s, completed_at = now()
                WHERE id = %s
            """, (str(e), req_id))
            db_conn.commit()
            return {"status": "blocked", "error_code": "CREDENTIAL_NOT_CONNECTED", "request_id": req_id}

        # ── Step 4: Webhook Path Resolution (n8n only) ───────────────────────
        webhook_path = ""
        if not is_direct:
            cur.execute("""
                SELECT webhook_path FROM provisioned_workflows
                WHERE connection_id = %s AND capability = %s AND status = 'active'
            """, (conn_id, capability))
            pw = cur.fetchone()
            if not pw:
                pw = ensure_executor_workflow(conn_dict, capability, db_conn=db_conn)
            webhook_path = pw["webhook_path"]

        # ── Step 5: Dispatch & Bounded Retry Loop ─────────────────────────────
        attempt = 0
        refreshed_on_401 = False

        while attempt < max_attempts:
            attempt += 1
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            if elapsed > max_duration_seconds:
                cur.execute("""
                    UPDATE action_requests
                    SET status = 'failed', error_code = 'RETRY_TIMEOUT',
                        error_detail = 'Exceeded maximum retry duration window', completed_at = now()
                    WHERE id = %s
                """, (req_id,))
                db_conn.commit()
                return {"status": "failed", "error_code": "RETRY_TIMEOUT", "request_id": req_id}

            cur.execute("""
                UPDATE action_requests
                SET status = 'dispatched', dispatched_at = now(), attempt_count = %s
                WHERE id = %s
            """, (attempt, req_id))
            db_conn.commit()

            req = ExecutorRequest(
                contract_version="1.1",
                request_id=req_id,
                organization_id=organization_id,
                connection_id=conn_id,
                capability=capability,
                action=action,
                http=http_instruction
            )

            try:
                resp: RawPlatformResponse = await exec_client.execute(req, webhook_path)
            except (N8nUnavailableError, DirectUnavailableError, ExecutorUnavailableError) as e:
                # Pre-send connection error: safely retryable
                err_code = "PLATFORM_UNAVAILABLE" if is_direct else "N8N_UNAVAILABLE"
                if attempt >= max_attempts:
                    cur.execute("""
                        UPDATE action_requests
                        SET status = 'failed', error_code = %s,
                            error_detail = %s, completed_at = now()
                        WHERE id = %s
                    """, (err_code, str(e)[:250], req_id))
                    db_conn.commit()
                    return {"status": "failed", "error_code": err_code, "request_id": req_id}
                await asyncio.sleep(1.0)
                continue

            except (N8nPostSendError, DirectPostSendError, ExecutorPostSendError) as e:
                # Post-send timeout/server error: outcome unknown for writes (except Calendar create_event)
                if capability == "calendar" and action == "create_event":
                    # Safe to retry due to deterministic event ID
                    if attempt >= max_attempts:
                        cur.execute("""
                            UPDATE action_requests
                            SET status = 'failed', error_code = 'PLATFORM_UNAVAILABLE',
                                error_detail = %s, completed_at = now()
                            WHERE id = %s
                        """, (str(e)[:250], req_id))
                        db_conn.commit()
                        return {"status": "failed", "error_code": "PLATFORM_UNAVAILABLE", "request_id": req_id}
                    await asyncio.sleep(1.5)
                    continue
                elif request_type == "QUERY":
                    # Query is safe to retry
                    if attempt >= max_attempts:
                        cur.execute("""
                            UPDATE action_requests
                            SET status = 'failed', error_code = 'PLATFORM_UNAVAILABLE',
                                error_detail = %s, completed_at = now()
                            WHERE id = %s
                        """, (str(e)[:250], req_id))
                        db_conn.commit()
                        return {"status": "failed", "error_code": "PLATFORM_UNAVAILABLE", "request_id": req_id}
                    await asyncio.sleep(1.0)
                    continue
                else:
                    # Non-idempotent EXECUTE: mark outcome_unknown, NO automatic retry
                    cur.execute("""
                        UPDATE action_requests
                        SET status = 'outcome_unknown', error_code = 'OUTCOME_UNKNOWN',
                            error_detail = %s, completed_at = now()
                        WHERE id = %s
                    """, (str(e)[:250], req_id))
                    db_conn.commit()
                    return {"status": "outcome_unknown", "error_code": "OUTCOME_UNKNOWN", "request_id": req_id}

            except N8nMisconfiguredError as e:
                # Re-provision workflow once and retry
                try:
                    pw = ensure_executor_workflow(conn_dict, capability, db_conn=db_conn)
                    webhook_path = pw["webhook_path"]
                except Exception:
                    pass
                if attempt >= max_attempts:
                    cur.execute("""
                        UPDATE action_requests
                        SET status = 'failed', error_code = 'EXECUTOR_MISCONFIGURED',
                            error_detail = %s, completed_at = now()
                        WHERE id = %s
                    """, (str(e)[:250], req_id))
                    db_conn.commit()
                    return {"status": "failed", "error_code": "EXECUTOR_MISCONFIGURED", "request_id": req_id}
                continue

            # ── Step 6: Platform Response Classification ─────────────────────
            p_status = resp.platform_status
            p_body = resp.platform_body
            p_headers = resp.platform_headers or {}

            # Classify error
            classified: Optional[ClassifiedError] = None
            if platform == "google":
                classified = classify_google_error(p_status, p_body, p_headers, action=action)
            elif platform == "slack":
                classified = classify_slack_error(p_status, p_body, p_headers)
            elif platform == "jira":
                classified = classify_jira_error(p_status, p_body, p_headers)

            # Check success condition
            is_success = False
            external_ids = {}

            if platform == "google":
                if classified and classified.code == "ALREADY_EXISTS_SUCCESS":
                    is_success = True
                elif 200 <= p_status < 300:
                    is_success = True
                    if isinstance(p_body, dict):
                        if action == "send_email":
                            external_ids["gmail_message_id"] = p_body.get("id")
                            external_ids["gmail_thread_id"] = p_body.get("threadId")
                        elif action == "create_event":
                            external_ids["google_event_id"] = p_body.get("id")
            elif platform == "slack":
                if 200 <= p_status < 300 and isinstance(p_body, dict) and p_body.get("ok"):
                    is_success = True
                    external_ids["slack_channel"] = p_body.get("channel")
                    external_ids["slack_ts"] = p_body.get("ts")
            elif platform == "jira":
                if 200 <= p_status < 300:
                    is_success = True
                    if isinstance(p_body, dict):
                        if action == "create_issue":
                            external_ids["jira_issue_key"] = p_body.get("key")
                            external_ids["jira_issue_id"] = p_body.get("id")
                        elif action == "add_comment":
                            external_ids["jira_comment_id"] = p_body.get("id")

            if is_success:
                cur.execute("""
                    UPDATE action_requests
                    SET status = 'succeeded', platform_status = %s,
                        external_ids = %s, completed_at = now()
                    WHERE id = %s
                """, (p_status, psycopg2.extras.Json(external_ids), req_id))
                db_conn.commit()
                return {
                    "status": "succeeded",
                    "request_id": req_id,
                    "platform_status": p_status,
                    "external_ids": external_ids,
                    "platform_body": p_body
                }

            # Handle failures
            if classified:
                if classified.needs_force_refresh and not refreshed_on_401:
                    refreshed_on_401 = True
                    try:
                        token = await get_valid_access_token(conn_id, force=True)
                        ensure_n8n_credential_synced(conn_dict, token, db_conn=db_conn)
                        continue  # retry with refreshed token
                    except Exception as e:
                        cur.execute("""
                            UPDATE action_requests
                            SET status = 'failed', error_code = 'CREDENTIAL_REFRESH_FAILED',
                                error_detail = %s, completed_at = now()
                            WHERE id = %s
                        """, (str(e)[:250], req_id))
                        db_conn.commit()
                        return {"status": "failed", "error_code": "CREDENTIAL_REFRESH_FAILED", "request_id": req_id}

                if classified.needs_reconnect:
                    mark_needs_reconnect(conn_id, classified.detail, db_conn=db_conn)

                if classified.is_retryable and attempt < max_attempts:
                    sleep_sec = min(classified.retry_after_seconds or (2.0 ** attempt), 10.0)
                    await asyncio.sleep(sleep_sec)
                    continue

                # Final failure
                cur.execute("""
                    UPDATE action_requests
                    SET status = 'failed', error_code = %s,
                        error_detail = %s, platform_status = %s, completed_at = now()
                    WHERE id = %s
                """, (classified.code, classified.detail[:250], p_status, req_id))
                db_conn.commit()
                return {
                    "status": "failed",
                    "error_code": classified.code,
                    "error_detail": classified.detail,
                    "platform_status": p_status,
                    "request_id": req_id
                }

        # Fallback if loop ended
        cur.execute("""
            UPDATE action_requests
            SET status = 'failed', error_code = 'MAX_ATTEMPTS_EXCEEDED', completed_at = now()
            WHERE id = %s
        """, (req_id,))
        db_conn.commit()
        return {"status": "failed", "error_code": "MAX_ATTEMPTS_EXCEEDED", "request_id": req_id}

    finally:
        db_conn.close()
