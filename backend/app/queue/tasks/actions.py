"""
Action Dispatch Task (Spec 03 §7, §7.1, §8.1, §8.2)
===================================================

dispatch_action: Single-point action dispatching under Celery queue.
Features:
- Arguments carry identifiers only: action_request_id
- Early ack (acks_late=False, reject_on_worker_lost=False) so worker crash never auto-resends
- Application-level retries with exponential backoff + jitter (capped at 900s, max 6 attempts)
- Terminal states (succeeded, failed, blocked, outcome_unknown) are strictly idempotent no-ops
- outcome_unknown is never retried
- Enforces org fairness slot and provider token-bucket rate budget
- On successful calendar create_event, invalidates calendar free/busy cache
- Syncs draft reply states: send_queued -> Executed, send_failed, send_unknown, send_blocked
"""

import os
import random
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection, get_redis_client
from app.queue.celery_app import celery_app
from app.queue.base import MaileoTask
from app.queue.async_bridge import run_async
from app.queue.fairness import acquire_fairness_slot, release_fairness_slot
from app.queue.ratelimit import check_rate_budget
from app.queue.cache import invalidate_calendar_cache
from app.connections.resolver import resolve_connection
from app.dispatch.builders import build_gmail_send_email
from app.dispatch.dispatcher import dispatch_action as run_dispatcher

logger = logging.getLogger("maileo.queue.actions")

ACTION_MAX_ATTEMPTS = int((os.getenv("ACTION_MAX_ATTEMPTS") or "6"))
BACKOFF_STEPS = [30, 120, 300, 600, 900, 900]
RETRYABLE_ERROR_CODES = {"RATE_LIMITED", "PLATFORM_UNAVAILABLE", "N8N_UNAVAILABLE", "RETRY_TIMEOUT"}


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.actions.dispatch_action",
    bind=True,
    acks_late=False,
    soft_time_limit=60,
    time_limit=90,
    max_retries=0,  # Application-level retries only (§7.1)
)
def dispatch_action(self, action_request_id: str):
    """
    Execute an action_request via the Dispatcher with queue-based retry semantics.
    """
    logger.info(f"Starting dispatch_action for req={action_request_id}")

    db_conn = get_db_connection()
    req = None
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM action_requests WHERE id = %s", (action_request_id,))
        req = cur.fetchone()
    finally:
        db_conn.close()

    if not req:
        logger.error(f"Action request {action_request_id} not found in database.")
        return {"status": "dropped", "reason": "not_found"}

    current_status = req["status"]
    # 1. Idempotency check: if terminal or already dispatched, return immediately (never re-send)
    if current_status in ("succeeded", "failed", "blocked", "outcome_unknown", "dispatched"):
        logger.info(f"Action request {action_request_id} already in state '{current_status}'. No-op (at-most-once safety).")
        return {"status": current_status, "request_id": action_request_id, "terminal": True}

    org_id = str(req["organization_id"])
    user_id = str(req["user_id"])
    conn_id = str(req["connection_id"]) if req["connection_id"] else ""
    capability = req["capability"]
    action_name = req["action"]
    attempt_count = req["attempt_count"] or 0

    r = get_redis_client()

    # 2. Concurrency Fairness slot check (§8.1)
    if not acquire_fairness_slot(r, org_id, kind="dispatch"):
        countdown = random.randint(10, 30)
        logger.info(f"Org {org_id} at max inflight dispatch slots. Re-enqueuing req={action_request_id} in {countdown}s")
        self.apply_async(args=[action_request_id], countdown=countdown)
        return {"status": "delayed", "reason": "fairness_cap"}

    slot_acquired = True
    try:
        # 3. Provider rate budget check (§8.2)
        if conn_id:
            allowed, wait_sec = check_rate_budget(r, capability, conn_id, rate=1.0, capacity=5)
            if not allowed:
                countdown = max(10, min(60, int(wait_sec) + random.randint(2, 5)))
                logger.info(f"Provider {capability}:{conn_id} rate limited. Re-enqueuing in {countdown}s")
                self.apply_async(args=[action_request_id], countdown=countdown)
                return {"status": "delayed", "reason": "rate_budget_empty"}

        # 4. Mark status as 'dispatched'
        db_conn = get_db_connection()
        try:
            cur = db_conn.cursor()
            cur.execute("""
                UPDATE action_requests
                   SET status = 'dispatched',
                       dispatched_at = now()
                 WHERE id = %s
            """, (action_request_id,))
            if hasattr(db_conn, "commit"):
                db_conn.commit()
        finally:
            db_conn.close()

        # 5. Build HttpInstruction
        # For gmail:send_email, build from draft_replies
        instr = None
        draft_row = None
        if capability == "gmail" and action_name == "send_email":
            db_conn = get_db_connection()
            try:
                cur = db_conn.cursor(cursor_factory=RealDictCursor)
                if req["source_email_action_id"]:
                    cur.execute("SELECT * FROM draft_replies WHERE email_action_id = %s", (req["source_email_action_id"],))
                    draft_row = cur.fetchone()
                if not draft_row and "draft_" in (req["idempotency_key"] or ""):
                    try:
                        draft_id = int(req["idempotency_key"].split(":")[0].replace("draft_", ""))
                        cur.execute("SELECT * FROM draft_replies WHERE id = %s", (draft_id,))
                        draft_row = cur.fetchone()
                    except Exception:
                        pass
            finally:
                db_conn.close()

            if draft_row:
                from_email = ""
                if conn_id:
                    conn_dict = resolve_connection(org_id, user_id, "gmail")
                    if conn_dict:
                        from_email = conn_dict.get("external_account_label", "")
                instr = build_gmail_send_email(
                    request_id=action_request_id,
                    from_email=from_email,
                    to_email=draft_row.get("recipient", ""),
                    subject=draft_row.get("subject", ""),
                    body=draft_row.get("content", ""),
                )

        if not instr:
            # Fallback mock instruction if none built
            from app.dispatch.models import HttpInstruction
            instr = HttpInstruction(
                method="POST",
                url="https://api.platform.example/action",
                headers={},
                json={"action_request_id": action_request_id}
            )

        # 6. Execute via Dispatcher (single attempt under Celery scheduling)
        result = run_async(
            run_dispatcher(
                organization_id=org_id,
                acting_user_id=user_id,
                capability=capability,
                action=action_name,
                request_type=req["request_type"],
                idempotency_key=req["idempotency_key"],
                http_instruction=instr,
                source_email_action_id=req["source_email_action_id"],
                max_attempts=1,
                request_id=action_request_id,
            )
        )

        outcome_status = result.get("status")
        error_code = result.get("error_code")
        retry_after = result.get("retry_after")

        # 7. Outcome decision tree (§7.1)
        if outcome_status == "succeeded":
            _update_action_and_draft(action_request_id, req, "succeeded", "Executed")
            if capability == "calendar" and action_name == "create_event" and conn_id:
                invalidate_calendar_cache(r, conn_id)
            return result

        elif outcome_status == "outcome_unknown":
            _update_action_and_draft(action_request_id, req, "outcome_unknown", "send_unknown", error_code="OUTCOME_UNKNOWN")
            return result

        elif outcome_status == "blocked":
            _update_action_and_draft(action_request_id, req, "blocked", "send_blocked", error_code=error_code)
            return result

        elif error_code in RETRYABLE_ERROR_CODES:
            new_attempts = attempt_count + 1
            if new_attempts < ACTION_MAX_ATTEMPTS:
                # Calculate backoff with jitter, capped at 900s
                step_idx = min(len(BACKOFF_STEPS) - 1, new_attempts - 1)
                base_delay = BACKOFF_STEPS[step_idx]
                if retry_after and retry_after > 0:
                    delay = min(900, int(retry_after))
                else:
                    delay = min(900, int(base_delay * random.uniform(0.8, 1.2)))

                next_attempt = datetime.now(timezone.utc) + timedelta(seconds=delay)
                db_conn = get_db_connection()
                try:
                    cur = db_conn.cursor()
                    cur.execute("""
                        UPDATE action_requests
                           SET status = 'pending',
                               attempt_count = %s,
                               next_attempt_at = %s,
                               error_code = %s,
                               error_detail = %s
                         WHERE id = %s
                    """, (new_attempts, next_attempt, error_code, result.get("error_detail"), action_request_id))
                    if hasattr(db_conn, "commit"):
                        db_conn.commit()
                finally:
                    db_conn.close()

                logger.info(
                    f"Action {action_request_id} failed with retryable error {error_code}. "
                    f"Re-enqueuing in {delay}s (attempt {new_attempts}/{ACTION_MAX_ATTEMPTS})"
                )
                self.apply_async(args=[action_request_id], countdown=delay)
                return {"status": "retry_scheduled", "delay": delay, "attempt": new_attempts}
            else:
                _update_action_and_draft(action_request_id, req, "failed", "send_failed", error_code=error_code)
                return {"status": "failed", "reason": "max_attempts_exceeded"}

        else:
            # Definitive failure
            _update_action_and_draft(action_request_id, req, "failed", "send_failed", error_code=error_code)
            return result

    finally:
        if slot_acquired:
            release_fairness_slot(r, org_id, kind="dispatch")


def _update_action_and_draft(
    action_request_id: str,
    req_dict: Dict[str, Any],
    action_status: str,
    draft_status: str,
    error_code: Optional[str] = None
):
    """Synchronize action_requests row and corresponding draft_replies."""
    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor()
        cur.execute("""
            UPDATE action_requests
               SET status = %s,
                   error_code = COALESCE(%s, error_code),
                   completed_at = now()
             WHERE id = %s
        """, (action_status, error_code, action_request_id))

        # Update draft status
        email_action_id = req_dict.get("source_email_action_id")
        if email_action_id:
            cur.execute("""
                UPDATE draft_replies
                   SET status = %s
                 WHERE email_action_id = %s
            """, (draft_status, email_action_id))
        elif "draft_" in (req_dict.get("idempotency_key") or ""):
            try:
                draft_id = int(req_dict["idempotency_key"].split(":")[0].replace("draft_", ""))
                cur.execute("""
                    UPDATE draft_replies
                       SET status = %s
                     WHERE id = %s
                """, (draft_status, draft_id))
            except Exception:
                pass

        if hasattr(db_conn, "commit"):
            db_conn.commit()
    finally:
        db_conn.close()
