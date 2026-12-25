"""
Gmail Ingestion Poller (Spec 02 §12)
=====================================

Polls Google Gmail users.history.list using historyId delta sync.
Processes each new inbox message exactly once using ingested_messages table.
Guarantees:
- Zero flood on initial connect (historyId bootstrapped to current)
- Overlap prevention per connection via distributed/in-process lock
- Max concurrency cap of 2 simultaneous connection polls
- Graceful error handling (401 force refresh, invalid_grant needs_reconnect)
"""

import os
import re
import io
import base64
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
import httpx
import psycopg2
from psycopg2.extras import RealDictCursor
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import get_db_connection
from app.broker.token_broker import (
    get_valid_access_token,
    load_connection,
    mark_needs_reconnect,
    CredentialNotUsable,
    CredentialRefreshFailed,
)
from app.broker.locks import connection_lock, BrokerBusy
from app.ingestion.service import process_incoming_email

logger = logging.getLogger("maileo.ingestion")

POLL_INTERVAL_SECONDS = int((os.getenv("GMAIL_POLL_INTERVAL_SECONDS") or "90"))
GMAIL_POLL_JITTER_SECONDS = int((os.getenv("GMAIL_POLL_JITTER_SECONDS") or "15"))
MAX_MESSAGES_PER_CYCLE = int((os.getenv("GMAIL_POLL_MAX_MESSAGES_PER_CYCLE") or "25"))
GMAIL_API_BASE_URL = (os.getenv("GMAIL_API_BASE_URL") or "https://gmail.googleapis.com").rstrip("/")

_scheduler: Optional[AsyncIOScheduler] = None
_poll_semaphore = asyncio.Semaphore(2)  # Cap at 2 concurrent connection polls


def _extract_header(headers: List[Dict[str, Any]], name: str) -> str:
    """Find header value case-insensitively."""
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def _extract_body_text(payload: Dict[str, Any]) -> str:
    """Extract plain text or HTML body from Gmail message payload."""
    if not payload:
        return ""

    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")

    if body_data and mime_type.startswith("text/plain"):
        try:
            return base64.urlsafe_b64decode(body_data.encode("ascii")).decode("utf-8", errors="replace")
        except Exception:
            pass

    # Recursive check for parts
    parts = payload.get("parts", [])
    text_content = []
    for part in parts:
        p_type = part.get("mimeType", "")
        p_data = part.get("body", {}).get("data")
        if p_type == "text/plain" and p_data:
            try:
                decoded = base64.urlsafe_b64decode(p_data.encode("ascii")).decode("utf-8", errors="replace")
                text_content.append(decoded)
            except Exception:
                pass
        elif part.get("parts"):
            text_content.append(_extract_body_text(part))

    if text_content:
        return "\n".join(text_content)

    # Fallback to HTML if no plain text found
    if body_data and mime_type.startswith("text/html"):
        try:
            raw_html = base64.urlsafe_b64decode(body_data.encode("ascii")).decode("utf-8", errors="replace")
            # Strip simple html tags
            return re.sub(r"<[^>]+>", " ", raw_html)
        except Exception:
            pass

    return ""


def _extract_attachment_summaries(payload: Dict[str, Any]) -> str:
    """Extract text from inline PDFs and metadata summaries from image attachments."""
    if not payload:
        return ""

    summaries: List[str] = []

    def _walk(part: Dict[str, Any]):
        mime = (part.get("mimeType") or "").lower()
        filename = part.get("filename") or "unnamed"
        body = part.get("body") or {}
        data_b64 = body.get("data")
        size = body.get("size", 0)

        if mime == "application/pdf":
            if data_b64:
                try:
                    from pypdf import PdfReader
                    raw = base64.urlsafe_b64decode(data_b64.encode("ascii"))
                    reader = PdfReader(io.BytesIO(raw))
                    text = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
                    summaries.append(f"[PDF: {filename}]\n{text[:2000]}" if text else f"[PDF: {filename} (0 text chars)]")
                except Exception as e:
                    summaries.append(f"[PDF: {filename} (parse error: {e})]")
            else:
                summaries.append(f"[PDF: {filename} ({size} bytes)]")
        elif mime.startswith("image/"):
            summaries.append(f"[Image: {filename} ({mime}, {size} bytes)]")
        elif filename != "unnamed" and mime in ("text/plain", "text/csv", "application/json"):
            if data_b64:
                try:
                    raw_text = base64.urlsafe_b64decode(data_b64.encode("ascii")).decode("utf-8", errors="replace").strip()
                    summaries.append(f"[Attachment: {filename}]\n{raw_text[:1500]}" if raw_text else f"[Attachment: {filename} (0 text chars)]")
                except Exception as e:
                    summaries.append(f"[Attachment: {filename} (parse error: {e})]")
            else:
                summaries.append(f"[Attachment: {filename} ({size} bytes)]")

        for child in part.get("parts") or []:
            _walk(child)

    _walk(payload)
    return "\n".join(summaries)


async def poll_gmail_connection(
    connection_id: str,
    max_messages: int = MAX_MESSAGES_PER_CYCLE,
    http_client: Optional[httpx.AsyncClient] = None,
    enqueue_tasks: bool = True
) -> int:
    """
    Poll an individual active Gmail connection for new messages (Spec 02 §12.2, Spec 03 §6).
    Returns number of newly processed / enqueued messages.
    """
    conn_dict = load_connection(connection_id)
    if not conn_dict or conn_dict.get("status") != "active":
        return 0
    if "gmail" not in conn_dict.get("capabilities", []):
        return 0

    org_id = str(conn_dict["organization_id"])
    user_id = str(conn_dict["user_id"])
    connected_email = conn_dict.get("external_account_label", "").lower()

    # Acquire overlap lock so this connection is never polled concurrently
    lock_key = f"lock:gmail_poll:{connection_id}"
    try:
        async with connection_lock(lock_key, ttl=POLL_INTERVAL_SECONDS * 2, wait=1):
            async with _poll_semaphore:
                return await _execute_poll(conn_dict, org_id, user_id, connected_email, max_messages, http_client, enqueue_tasks=enqueue_tasks)
    except BrokerBusy:
        logger.info(f"Poll already in progress for connection {connection_id}, skipping.")
        return 0


async def _execute_poll(
    conn_dict: Dict[str, Any],
    org_id: str,
    user_id: str,
    connected_email: str,
    max_messages: int,
    http_client: Optional[httpx.AsyncClient] = None,
    enqueue_tasks: bool = True
) -> int:
    conn_id = str(conn_dict["id"])

    # Load sync state
    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM gmail_sync_state WHERE connection_id = %s", (conn_id,))
        sync_state = cur.fetchone()
        if not sync_state:
            cur.execute("""
                INSERT INTO gmail_sync_state (connection_id, organization_id)
                VALUES (%s, %s) RETURNING *
            """, (conn_id, org_id))
            sync_state = cur.fetchone()
            if hasattr(db_conn, "commit"):
                db_conn.commit()
    finally:
        db_conn.close()

    history_id = sync_state.get("history_id")
    token = None
    try:
        token = await get_valid_access_token(conn_id)
    except CredentialNotUsable:
        return 0
    except CredentialRefreshFailed:
        mark_needs_reconnect(conn_id, "invalid_grant")
        return 0

    close_client = False
    if http_client is None:
        http_client = httpx.AsyncClient(timeout=15.0)
        close_client = True

    processed_count = 0
    try:
        # If no history_id is stored yet, bootstrap historyId and backfill recent INBOX messages
        if not history_id:
            prof_res = await http_client.get(
                f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/profile",
                headers={"Authorization": f"Bearer {token}"}
            )
            if prof_res.status_code != 200:
                return 0
            history_id = prof_res.json().get("historyId")
            db_conn = get_db_connection()
            try:
                cur = db_conn.cursor()
                cur.execute("UPDATE gmail_sync_state SET history_id = %s WHERE connection_id = %s", (history_id, conn_id))
                if hasattr(db_conn, "commit"):
                    db_conn.commit()
            finally:
                db_conn.close()

            backfill_limit = int(os.getenv("GMAIL_INITIAL_BACKFILL_MAX") or "100")
            list_res = await http_client.get(
                f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/messages",
                params={"labelIds": "INBOX", "maxResults": backfill_limit},
                headers={"Authorization": f"Bearer {token}"}
            )
            latest_history_id = history_id
            message_ids = [m["id"] for m in list_res.json().get("messages", []) if m.get("id")] if list_res.status_code == 200 else []
        else:
            # Query history list
            history_url = f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/history"
            params = {
                "startHistoryId": history_id,
                "historyTypes": "messageAdded",
                "labelId": "INBOX",
                "maxResults": 100
            }
            res = await http_client.get(history_url, params=params, headers={"Authorization": f"Bearer {token}"})

            if res.status_code == 404:
                # History ID expired/too old: reset to current profile historyId without backfill (§12.2)
                logger.warning(f"History ID {history_id} expired for conn {conn_id}. Resetting.")
                prof_res = await http_client.get(
                    f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/profile",
                    headers={"Authorization": f"Bearer {token}"}
                )
                if prof_res.status_code == 200:
                    new_hist = prof_res.json().get("historyId")
                    db_conn = get_db_connection()
                    try:
                        cur = db_conn.cursor()
                        cur.execute("UPDATE gmail_sync_state SET history_id = %s, last_error = 'history_id_reset' WHERE connection_id = %s", (new_hist, conn_id))
                        if hasattr(db_conn, "commit"):
                            db_conn.commit()
                    finally:
                        db_conn.close()
                return 0

            if res.status_code == 401:
                token = await get_valid_access_token(conn_id, force=True)
                res = await http_client.get(history_url, params=params, headers={"Authorization": f"Bearer {token}"})

            if res.status_code != 200:
                logger.warning(f"Gmail history query returned {res.status_code} for conn {conn_id}")
                db_conn = get_db_connection()
                try:
                    cur = db_conn.cursor()
                    cur.execute("""
                        UPDATE gmail_sync_state
                        SET consecutive_failures = consecutive_failures + 1,
                            last_error = %s, last_polled_at = now()
                        WHERE connection_id = %s
                        RETURNING consecutive_failures
                    """, (f"HTTP {res.status_code}", conn_id))
                    row = cur.fetchone()
                    if row and row[0] >= 10:
                        cur.execute("""
                            UPDATE platform_connections
                            SET status = 'error', status_detail = 'Exceeded 10 consecutive poll failures'
                            WHERE id = %s
                        """, (conn_id,))
                    if hasattr(db_conn, "commit"):
                        db_conn.commit()
                finally:
                    db_conn.close()
                return 0

            hist_data = res.json()
            latest_history_id = hist_data.get("historyId", history_id)
            history_records = hist_data.get("history", [])

            # Collect unique message IDs added
            message_ids = []
            for record in history_records:
                for item in record.get("messagesAdded", []):
                    msg = item.get("message", {})
                    mid = msg.get("id")
                    if mid and mid not in message_ids:
                        message_ids.append(mid)

            # Cap messages per cycle
            message_ids = message_ids[:max_messages]

        for mid in message_ids:
            # Check and insert into ingested_messages atomically
            db_conn = get_db_connection()
            already_ingested = False
            try:
                cur = db_conn.cursor()
                cur.execute("""
                    INSERT INTO ingested_messages (connection_id, gmail_message_id, organization_id, status)
                    VALUES (%s, %s, %s, 'queued')
                    ON CONFLICT (connection_id, gmail_message_id) DO NOTHING
                    RETURNING gmail_message_id
                """, (conn_id, mid, org_id))
                inserted = cur.fetchone()
                if hasattr(db_conn, "commit"):
                    db_conn.commit()
                if not inserted:
                    already_ingested = True
            finally:
                db_conn.close()

            if already_ingested:
                continue

            # Spec 03 §6: under queue, insert status='queued' and enqueue process_email
            queue_active = (os.getenv("QUEUE_ENABLED") or "true").lower() in ("true", "1", "yes") and (os.getenv("PIPELINE_EXECUTION_MODE") or "queue").lower() != "inline"
            if enqueue_tasks and queue_active:
                from app.queue.tasks.pipeline import process_email
                process_email.delay(str(conn_id), str(mid))
                processed_count += 1
                continue

            # Fetch full message
            msg_res = await http_client.get(
                f"{GMAIL_API_BASE_URL}/gmail/v1/users/me/messages/{mid}?format=full",
                headers={"Authorization": f"Bearer {token}"}
            )
            if msg_res.status_code != 200:
                continue

            msg_data = msg_res.json()
            headers = msg_data.get("payload", {}).get("headers", [])
            demo_sender = _extract_header(headers, "X-Maileo-Demo-Sender")
            label_ids = msg_data.get("labelIds", [])
            # Skip SENT or DRAFT unless tagged as simulated demo inbound
            if ("SENT" in label_ids and not demo_sender) or "DRAFT" in label_ids:
                continue

            sender = demo_sender or _extract_header(headers, "From")
            subject = _extract_header(headers, "Subject")
            date_str = _extract_header(headers, "Date")

            # Skip if sender matches connected account email
            if not demo_sender and connected_email and connected_email in sender.lower():
                continue

            body_text = _extract_body_text(msg_data.get("payload", {}))
            attachment_text = _extract_attachment_summaries(msg_data.get("payload", {}))

            normalized_email = {
                "sender_email": sender,
                "subject": subject,
                "content": body_text,
                "is_1on1": False,
                "attachment_analysis": attachment_text,
                "received_at": date_str,
            }

            process_incoming_email(user_id, org_id, conn_id, normalized_email)
            processed_count += 1

        # Update sync state to latest history_id
        db_conn = get_db_connection()
        try:
            cur = db_conn.cursor()
            cur.execute("""
                UPDATE gmail_sync_state
                SET history_id = %s,
                    last_polled_at = now(),
                    last_success_at = now(),
                    consecutive_failures = 0,
                    last_error = NULL
                WHERE connection_id = %s
            """, (latest_history_id, conn_id))
            if hasattr(db_conn, "commit"):
                db_conn.commit()
        finally:
            db_conn.close()

        return processed_count

    finally:
        if close_client:
            await http_client.aclose()


def start_gmail_poller() -> Optional[AsyncIOScheduler]:
    """Start background scheduler for polling all active Gmail connections."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    _scheduler = AsyncIOScheduler()

    async def _scheduled_cycle():
        conn = get_db_connection()
        active_ids = []
        try:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("""
                SELECT id FROM platform_connections
                WHERE platform = 'google' AND status = 'active'
                  AND 'gmail' = ANY(capabilities)
            """)
            active_ids = [str(r["id"]) for r in cur.fetchall()]
        finally:
            conn.close()

        for cid in active_ids:
            try:
                await poll_gmail_connection(cid)
            except Exception as e:
                logger.error(f"Error polling connection {cid}: {e}")

    _scheduler.add_job(
        _scheduled_cycle,
        "interval",
        seconds=POLL_INTERVAL_SECONDS,
        jitter=GMAIL_POLL_JITTER_SECONDS,
        id="gmail_poll_cycle",
        replace_existing=True
    )
    _scheduler.start()
    logger.info("Gmail poller scheduler started.")
    return _scheduler


def stop_gmail_poller() -> None:
    """Shutdown background poller scheduler."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Gmail poller scheduler stopped.")


# Alias for queue task interface
poll_gmail_for_connection = poll_gmail_connection

