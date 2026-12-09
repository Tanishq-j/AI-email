"""
Pipeline Email Processing Task (Spec 03 §5, §7, §8.1)
=====================================================

process_email: Ingests and processes a single email through the LangGraph pipeline.
Features:
- Arguments carry identifiers only: (connection_id, gmail_message_id)
- Per-organization fairness slot check (limit 2 inflight)
- Sets ingested_messages status (processing -> done / failed)
- Sets email_actions processing_status and provider_message_id
- Strictly idempotent: re-running for the same message updates instead of duplicating
"""

import os
import random
import logging
from typing import Dict, Any, Optional
import httpx
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection, get_redis_client
from app.queue.celery_app import celery_app
from app.queue.base import MaileoTask
from app.queue.async_bridge import run_async
from app.queue.fairness import acquire_fairness_slot, release_fairness_slot
from app.broker.token_broker import get_valid_access_token, load_connection
from app.ingestion.gmail_poller import _extract_header, _extract_body_text, _extract_attachment_summaries
from app.ingestion.service import process_incoming_email

logger = logging.getLogger("maileo.queue.pipeline")
GMAIL_API_BASE_URL = (os.getenv("GMAIL_API_BASE_URL") or "https://gmail.googleapis.com").rstrip("/")


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.pipeline.process_email",
    bind=True,
    acks_late=True,
    max_retries=3,
    soft_time_limit=150,
    time_limit=180,
)
def process_email(self, connection_id: str, gmail_message_id: str):
    """
    Process an incoming email identified by connection_id and gmail_message_id.
    """
    logger.info(f"Starting process_email conn={connection_id} msg={gmail_message_id}")

    # 1. Resolve connection & organization details
    db_conn = get_db_connection()
    conn_info = None
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id, organization_id, user_id, external_account_label, status
              FROM platform_connections
             WHERE id = %s
        """, (connection_id,))
        conn_info = cur.fetchone()
    finally:
        db_conn.close()

    if not conn_info or conn_info["status"] != "active":
        logger.warning(f"Connection {connection_id} not found or inactive. Dropping process_email.")
        return {"status": "dropped", "reason": "connection_inactive"}

    org_id = str(conn_info["organization_id"])
    user_id = str(conn_info["user_id"])
    connected_email = (conn_info["external_account_label"] or "").lower()

    # 2. Per-organization fairness check (§8.1)
    r = get_redis_client()
    if not acquire_fairness_slot(r, org_id, kind="pipeline"):
        countdown = random.randint(20, 50)
        logger.info(f"Org {org_id} at max inflight pipeline slots. Re-enqueuing task in {countdown}s")
        # Re-enqueue without consuming retry attempt
        self.apply_async(args=[connection_id, gmail_message_id], countdown=countdown)
        return {"status": "delayed", "reason": "fairness_cap"}

    slot_acquired = True
    try:
        # 3. Mark ingested_messages as 'processing'
        db_conn = get_db_connection()
        try:
            cur = db_conn.cursor()
            cur.execute("""
                UPDATE ingested_messages
                   SET status = 'processing',
                       attempts = attempts + 1,
                       updated_at = now()
                 WHERE connection_id = %s AND gmail_message_id = %s
            """, (connection_id, gmail_message_id))
            if hasattr(db_conn, "commit"):
                db_conn.commit()
        finally:
            db_conn.close()

        # 4. Fetch full email from Gmail API using async bridge
        async def _fetch_and_parse():
            token = await get_valid_access_token(connection_id)
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.get(
                    f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/messages/{gmail_message_id}?format=full",
                    headers={"Authorization": f"Bearer {token}"}
                )
                if res.status_code == 401:
                    token = await get_valid_access_token(connection_id, force=True)
                    res = await client.get(
                        f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/messages/{gmail_message_id}?format=full",
                        headers={"Authorization": f"Bearer {token}"}
                    )
                if res.status_code != 200:
                    raise RuntimeError(f"Failed to fetch Gmail message {gmail_message_id}: HTTP {res.status_code}")
                return res.json()

        try:
            msg_data = run_async(_fetch_and_parse())
        except Exception as fetch_err:
            logger.error(f"Error fetching message content for {gmail_message_id}: {fetch_err}")
            raise fetch_err

        headers = msg_data.get("payload", {}).get("headers", [])
        demo_sender = _extract_header(headers, "X-Maileo-Demo-Sender")
        label_ids = msg_data.get("labelIds", [])
        if ("SENT" in label_ids and not demo_sender) or "DRAFT" in label_ids:
            logger.info(f"Skipping SENT/DRAFT message {gmail_message_id}")
            _mark_ingested_status(connection_id, gmail_message_id, "done")
            return {"status": "skipped", "reason": "sent_or_draft"}

        sender = demo_sender or _extract_header(headers, "From")
        subject = _extract_header(headers, "Subject")
        date_str = _extract_header(headers, "Date")

        if not demo_sender and connected_email and connected_email in sender.lower():
            logger.info(f"Skipping self-sent message {gmail_message_id}")
            _mark_ingested_status(connection_id, gmail_message_id, "done")
            return {"status": "skipped", "reason": "self_sent"}

        body_text = _extract_body_text(msg_data.get("payload", {}))
        attachment_text = _extract_attachment_summaries(msg_data.get("payload", {}))

        normalized_email = {
            "sender_email": sender,
            "subject": subject,
            "content": body_text,
            "is_1on1": False,
            "attachment_analysis": attachment_text,
            "received_at": date_str,
            "provider_message_id": gmail_message_id,
        }

        # 5. Execute pipeline
        result = process_incoming_email(user_id, org_id, connection_id, normalized_email)

        # 6. Mark ingested_messages as 'done' and update email_actions
        action_id = result.get("email_action_id")
        db_conn = get_db_connection()
        try:
            cur = db_conn.cursor()
            cur.execute("""
                UPDATE ingested_messages
                   SET status = 'done',
                       updated_at = now()
                 WHERE connection_id = %s AND gmail_message_id = %s
            """, (connection_id, gmail_message_id))

            if action_id:
                cur.execute("""
                    UPDATE email_actions
                       SET processing_status = 'done',
                           provider_message_id = %s,
                           source_connection_id = %s,
                           processing_error = NULL
                     WHERE id = %s
                """, (gmail_message_id, connection_id, action_id))

            if hasattr(db_conn, "commit"):
                db_conn.commit()
        finally:
            db_conn.close()

        # Spec 04 §8.1: Enqueue private Gmail context ingestion
        if action_id:
            try:
                from app.queue.tasks.context_tasks import ingest_gmail_context
                ingest_gmail_context.delay(str(action_id))
            except Exception as ctx_err:
                logger.warning(f"Failed to enqueue ingest_gmail_context for {action_id}: {ctx_err}")

        logger.info(f"Successfully processed email {gmail_message_id} -> action_id={action_id}")
        return {"status": "done", "action_id": action_id}

    except Exception as exc:
        logger.error(f"process_email failed for {gmail_message_id}: {exc}")
        _mark_ingested_status(connection_id, gmail_message_id, "failed", error=str(exc))
        countdown = min(600, 60 * (2 ** self.request.retries)) + random.randint(5, 20)
        raise self.retry(exc=exc, countdown=countdown)

    finally:
        if slot_acquired:
            release_fairness_slot(r, org_id, kind="pipeline")


def _mark_ingested_status(conn_id: str, mid: str, status: str, error: Optional[str] = None):
    """Helper to update ingested_messages status and error."""
    try:
        db = get_db_connection()
        try:
            cur = db.cursor()
            cur.execute("""
                UPDATE ingested_messages
                   SET status = %s,
                       last_error = %s,
                       updated_at = now()
                 WHERE connection_id = %s AND gmail_message_id = %s
            """, (status, error[:500] if error else None, conn_id, mid))
            if hasattr(db, "commit"):
                db.commit()
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Failed to update ingested_messages status: {e}")
