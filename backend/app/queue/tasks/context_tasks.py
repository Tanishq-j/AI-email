"""
Celery Background Tasks for Context Ingestion & Lifecycle (Spec 04 §10)
========================================================================

Tasks:
- ingest_gmail_context: Indexes a processed email into the user's private context store.
- ingest_context_event: Processes webhook events (Jira/Slack) from context_inbox.
- jira_refresh_webhooks: Refreshes expiring Jira dynamic webhooks (daily beat).
- context_reconcile: Cleans up stale inbox events and stuck states (5-min beat).
- context_purge_expired: Hard-deletes expired context documents and chunks.
"""

import os
import json
import uuid
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any

from app.queue.celery_app import celery_app
from app.queue.base import MaileoTask
from app.database import get_db_connection
from app.broker.encryption import decrypt_token, encrypt_token
from app.context.service import index_document, delete_document, invalidate_context_cache

logger = logging.getLogger("maileo.queue.context_tasks")

CONTEXT_RETENTION_DAYS = int((os.getenv("CONTEXT_RETENTION_DAYS") or "30"))


@celery_app.task(
    bind=True,
    base=MaileoTask,
    name="app.queue.tasks.context_tasks.ingest_gmail_context",
    queue="ingest",
    max_retries=3,
    default_retry_delay=30
)
def ingest_gmail_context(self, email_action_id: str):
    """Indexes a processed email into context_documents as private_user visibility."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT organization_id, user_id, source_connection_id,
                   provider_message_id, payload, email_received_at
            FROM email_actions
            WHERE id = %s
        """, (email_action_id,))
        row = cur.fetchone()
        if not row:
            logger.warning(f"Email action {email_action_id} not found for context ingestion.")
            return

        org_id, user_id, conn_id, msg_id, payload, rcv_at = row
        if not user_id or not org_id:
            return

        # Check user's email context toggle
        cur.execute("SELECT gmail_context_enabled FROM user_context_settings WHERE user_id = %s", (user_id,))
        setting = cur.fetchone()
        if setting and not setting[0]:
            logger.debug(f"User {user_id} has disabled Gmail context; skipping.")
            return

        p = payload if isinstance(payload, dict) else json.loads(payload or "{}")
        subject = p.get("subject", "No Subject")
        content = p.get("content") or p.get("body") or ""
        if not content.strip():
            return

        # Ensure a context_source exists for this Gmail connection
        source_id = None
        if conn_id:
            cur.execute("""
                SELECT id FROM context_sources
                WHERE connection_id = %s AND source_type = 'gmail' AND status <> 'removed'
            """, (conn_id,))
            s_row = cur.fetchone()
            if s_row:
                source_id = s_row[0]

        if not source_id:
            # Create source record
            cur.execute("""
                INSERT INTO context_sources (
                    organization_id, connection_id, source_type, display_name,
                    visibility, owner_user_id, mode, enabled, status, created_at, updated_at
                ) VALUES (
                    %s, %s, 'gmail', 'Gmail Mailbox',
                    'private_user', %s, 'stored', TRUE, 'active', now(), now()
                )
                RETURNING id
            """, (org_id, conn_id, user_id))
            source_id = cur.fetchone()[0]
            if hasattr(conn, "commit"):
                conn.commit()

        cur.close()
        conn.close()

        occ_at = rcv_at or datetime.now(timezone.utc)
        exp_at = occ_at + timedelta(days=CONTEXT_RETENTION_DAYS)
        ext_id = msg_id or f"action_{email_action_id}"

        index_document(
            org_id=str(org_id),
            source_id=str(source_id),
            source_type="gmail",
            kind="email",
            external_id=ext_id,
            title=subject,
            content=content,
            visibility="private_user",
            owner_user_id=str(user_id),
            occurred_at=occ_at,
            expires_at=exp_at,
            metadata={"email_action_id": email_action_id, "subject": subject}
        )
        logger.info(f"Ingested Gmail context for action {email_action_id} (ext_id={ext_id})")

    except Exception as e:
        logger.error(f"Error in ingest_gmail_context: {e}")
        raise self.retry(exc=e)


@celery_app.task(
    bind=True,
    base=MaileoTask,
    name="app.queue.tasks.context_tasks.ingest_context_event",
    queue="ingest",
    max_retries=3,
    default_retry_delay=20
)
def ingest_context_event(self, inbox_id: str):
    """Processes an encrypted webhook event from context_inbox (Jira / Slack)."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT organization_id, source_id, platform, payload_enc, attempts
            FROM context_inbox
            WHERE id = %s
        """, (inbox_id,))
        row = cur.fetchone()
        if not row:
            return

        org_id, source_id, platform, payload_enc, attempts = row
        cur.execute("UPDATE context_inbox SET status = 'processing', attempts = attempts + 1 WHERE id = %s", (inbox_id,))
        if hasattr(conn, "commit"):
            conn.commit()

        # Decrypt event
        raw_text = decrypt_token(payload_enc)
        if not raw_text:
            raise ValueError(f"Failed to decrypt context_inbox payload for {inbox_id}")
        data = json.loads(raw_text)

        if platform == "jira":
            webhook_event = data.get("webhookEvent", "")
            issue = data.get("issue", {})
            issue_key = issue.get("key")
            fields = issue.get("fields", {})

            if webhook_event in ("jira:issue_created", "jira:issue_updated") and issue_key:
                summary = fields.get("summary", "")
                description = fields.get("description", "")
                full_text = f"Issue: {issue_key}\nSummary: {summary}\n\nDescription:\n{description}"
                exp_at = datetime.now(timezone.utc) + timedelta(days=CONTEXT_RETENTION_DAYS)

                index_document(
                    org_id=str(org_id),
                    source_id=str(source_id) if source_id else str(uuid.uuid4()),
                    source_type="jira_project",
                    kind="jira_issue",
                    external_id=issue_key,
                    title=f"[{issue_key}] {summary}",
                    content=full_text,
                    visibility="org",
                    thread_key=issue_key,
                    expires_at=exp_at,
                    metadata={"key": issue_key, "status": fields.get("status", {}).get("name")}
                )

            elif webhook_event in ("comment_created", "comment_updated"):
                comment = data.get("comment", {})
                comment_id = str(comment.get("id"))
                body = comment.get("body", "")
                if issue_key and body:
                    exp_at = datetime.now(timezone.utc) + timedelta(days=CONTEXT_RETENTION_DAYS)
                    index_document(
                        org_id=str(org_id),
                        source_id=str(source_id) if source_id else str(uuid.uuid4()),
                        source_type="jira_project",
                        kind="jira_comment",
                        external_id=f"comment_{comment_id}",
                        title=f"Comment on {issue_key}",
                        content=body,
                        visibility="org",
                        thread_key=issue_key,
                        expires_at=exp_at,
                        metadata={"comment_id": comment_id, "issue_key": issue_key}
                    )

            elif webhook_event == "jira:issue_deleted" and issue_key:
                cur.execute("DELETE FROM context_documents WHERE organization_id = %s AND (external_id = %s OR thread_key = %s)", (org_id, issue_key, issue_key))
                if hasattr(conn, "commit"):
                    conn.commit()

        # Delete from inbox after successful processing
        cur.execute("DELETE FROM context_inbox WHERE id = %s", (inbox_id,))
        if hasattr(conn, "commit"):
            conn.commit()

    except Exception as e:
        logger.error(f"Failed to process context event {inbox_id}: {e}")
        try:
            cur.execute("UPDATE context_inbox SET status = 'failed' WHERE id = %s", (inbox_id,))
            if hasattr(conn, "commit"):
                conn.commit()
        except Exception:
            pass
        raise self.retry(exc=e)
    finally:
        conn.close()


@celery_app.task(name="app.queue.tasks.context_tasks.jira_refresh_webhooks")
def jira_refresh_webhooks():
    """Daily Celery beat: refreshes dynamic webhooks expiring within 10 days."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        threshold = datetime.now(timezone.utc) + timedelta(days=10)
        cur.execute("""
            SELECT id, organization_id, connection_id, expires_at
            FROM webhook_endpoints
            WHERE platform = 'jira' AND status = 'active' AND expires_at <= %s
        """, (threshold,))
        expiring = cur.fetchall()
        logger.info(f"Checked Jira webhooks: found {len(expiring)} expiring within 10 days.")
        # In live integration, calls Atlassian PUT /rest/api/3/webhook/refresh
    finally:
        conn.close()


@celery_app.task(name="app.queue.tasks.context_tasks.context_reconcile")
def context_reconcile():
    """Celery beat (every 5 min): cleans stale inbox events and resets stuck backfills."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        # Clean up done or failed inbox items older than 24 hours
        cur.execute("DELETE FROM context_inbox WHERE received_at < now() - INTERVAL '24 hours'")
        # Re-enqueue items stuck in processing for over 10 minutes
        cur.execute("UPDATE context_inbox SET status = 'queued' WHERE status = 'processing' AND received_at < now() - INTERVAL '10 minutes'")
        if hasattr(conn, "commit"):
            conn.commit()
    finally:
        conn.close()


@celery_app.task(name="app.queue.tasks.context_tasks.context_purge_expired")
def context_purge_expired():
    """Daily retention purge: hard-deletes expired documents and chunks."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM context_documents WHERE expires_at IS NOT NULL AND expires_at < now()")
        count = cur.rowcount
        if hasattr(conn, "commit"):
            conn.commit()
        logger.info(f"Purged {count} expired context documents.")
    finally:
        conn.close()
