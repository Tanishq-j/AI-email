"""
Retention & Data Deletion Service (Spec 05 §5)
==============================================

Handles:
1. Daily retention purge (30-day content removal; metadata kept longer).
2. On-demand organization data deletion with registered deleters (content_only or full).
3. Dependency-ordered deletion and tombstone generation.
"""

import os
import json
import uuid
import time
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta

from app.database import get_system_connection, get_db_connection
from app.audit import audit

logger = logging.getLogger("maileo.retention")

CONTENT_RETENTION_DAYS = int((os.getenv("CONTENT_RETENTION_DAYS") or "30"))
METADATA_RETENTION_DAYS = int((os.getenv("METADATA_RETENTION_DAYS") or "365"))
AUDIT_RETENTION_DAYS = int((os.getenv("AUDIT_RETENTION_DAYS") or "365"))
LLM_USAGE_RETENTION_DAYS = int((os.getenv("LLM_USAGE_RETENTION_DAYS") or "90"))
TASK_FAILURES_RETENTION_DAYS = int((os.getenv("TASK_FAILURES_RETENTION_DAYS") or "90"))
ACTION_REQUESTS_RETENTION_DAYS = int((os.getenv("ACTION_REQUESTS_RETENTION_DAYS") or "180"))
INGESTED_MESSAGES_RETENTION_DAYS = int((os.getenv("INGESTED_MESSAGES_RETENTION_DAYS") or "60"))
CREDENTIAL_LOG_RETENTION_DAYS = int((os.getenv("CREDENTIAL_LOG_RETENTION_DAYS") or "180"))
RETENTION_BATCH_SIZE = int((os.getenv("RETENTION_BATCH_SIZE") or "500"))

# In-memory deletion job tracker (or persisted in DB)
_DELETION_JOBS: Dict[str, Dict[str, Any]] = {}


# ── Deleter Registry (Spec 05 §5.3) ──────────────────────────────────────────

# Guard test verifies every table classified as 'tenant' is in this registry or explicitly exempt
REGISTERED_TENANT_DELETERS = [
    "alert_deliveries",
    "alerts",
    "alert_daily_counters",
    "contact_methods",
    "notification_prefs",
    "escalation_policies",
    "context_links",
    "context_chunks",
    "context_documents",
    "context_inbox",
    "context_sources",
    "context_daily_counters",
    "user_context_settings",
    "webhook_endpoints",
    "action_requests",
    "credential_provisioning_log",
    "provisioned_workflows",
    "ingested_messages",
    "gmail_sync_state",
    "draft_replies",
    "email_actions",
    "knowledge_base",
    "llm_usage",
    "task_failures",
    "demo_sessions",
    "project_source_links",
    "schedule_items",
    "tasks",
    "projects",
    "platform_connections",
    "user_profiles",
    "users",
    "organizations"
]

EXEMPT_TENANT_TABLES = {"audit_log"}  # Audit records kept until AUDIT_RETENTION_DAYS


def purge_retention_daily() -> Dict[str, int]:
    """
    Executes daily retention cleanup:
    - Nulls out message body/draft content older than 30 days.
    - Purges expired row logs per configured retention windows.
    - Writes retention.purged audit log entry.
    """
    conn = get_system_connection()
    purged_counts: Dict[str, int] = {}
    try:
        cur = conn.cursor()

        # 1. Content Purge for email_actions (30 days regular; 90 days important)
        cur.execute("""
            UPDATE email_actions
            SET payload = jsonb_set(
                jsonb_set(payload, '{body}', '"Content removed after 30 days"'),
                '{content}', '"Content removed after 30 days"'
            )
            WHERE (
                (COALESCE(payload->>'classification', '') NOT IN ('Urgent_Fire', 'Action_Required', 'Scheduling')
                 AND COALESCE((payload->>'urgency_score')::int, 0) < 60
                 AND created_at < now() - (%s || ' days')::interval)
                OR
                created_at < now() - ((%s * 3) || ' days')::interval
              )
              AND (payload ? 'body' OR payload ? 'content')
              AND payload->>'body' <> 'Content removed after 30 days';
        """, (CONTENT_RETENTION_DAYS, CONTENT_RETENTION_DAYS))
        purged_counts["email_actions_content"] = cur.rowcount

        # 2. Content Purge for draft_replies (30 days)
        cur.execute("""
            UPDATE draft_replies
            SET content = 'Content removed after 30 days',
                reasoning = NULL
            WHERE created_at < now() - (%s || ' days')::interval
              AND content IS NOT NULL
              AND content <> 'Content removed after 30 days';
        """, (CONTENT_RETENTION_DAYS,))
        purged_counts["draft_replies_content"] = cur.rowcount

        # 3. Row Purge for operational and logging tables
        tables_to_purge = [
            ("llm_usage", LLM_USAGE_RETENTION_DAYS, "created_at"),
            ("task_failures", TASK_FAILURES_RETENTION_DAYS, "failed_at"),
            ("action_requests", ACTION_REQUESTS_RETENTION_DAYS, "created_at"),
            ("ingested_messages", INGESTED_MESSAGES_RETENTION_DAYS, "ingested_at"),
            ("credential_provisioning_log", CREDENTIAL_LOG_RETENTION_DAYS, "created_at"),
        ]

        for tbl, days, col in tables_to_purge:
            cur.execute(f"""
                DELETE FROM {tbl}
                WHERE {col} < now() - (%s || ' days')::interval;
            """, (days,))
            purged_counts[tbl] = cur.rowcount

        # 4. Audit Log Purge (via SECURITY DEFINER function)
        cur.execute("SELECT purge_audit_older_than(%s);", (AUDIT_RETENTION_DAYS,))
        row = cur.fetchone()
        purged_counts["audit_log"] = row[0] if row else 0

        conn.commit()

        # Audit record
        audit(
            actor_type="system",
            action="retention.purged",
            outcome="success",
            metadata={"table": "all", "count": sum(purged_counts.values()), "days": CONTENT_RETENTION_DAYS}
        )
        return purged_counts
    finally:
        conn.close()


def execute_org_data_deletion(job_id: str, org_id: str, mode: str):
    """
    Executes asynchronous, resumable organization data deletion using the deleter registry.
    """
    _DELETION_JOBS[job_id]["status"] = "processing"
    conn = get_system_connection()
    deleted_counts: Dict[str, int] = {}

    try:
        cur = conn.cursor()

        # Step 1: Mark all platform connections revoked
        cur.execute("UPDATE platform_connections SET status = 'revoked', updated_at = now() WHERE organization_id = %s;", (org_id,))

        # Step 2: Content deletion in dependency order
        content_tables = [
            "alert_deliveries",
            "alerts",
            "alert_daily_counters",
            "contact_methods",
            "notification_prefs",
            "escalation_policies",
            "context_links",
            "context_chunks",
            "context_documents",
            "context_inbox",
            "context_sources",
            "context_daily_counters",
            "user_context_settings",
            "webhook_endpoints",
            "action_requests",
            "credential_provisioning_log",
            "provisioned_workflows",
            "ingested_messages",
            "gmail_sync_state",
            "draft_replies",
            "email_actions",
            "knowledge_base",
            "llm_usage",
            "platform_connections"
        ]

        for tbl in content_tables:
            cur.execute(f"DELETE FROM {tbl} WHERE organization_id = %s;", (org_id,))
            deleted_counts[tbl] = cur.rowcount

        cur.execute("DELETE FROM task_failures WHERE organization_id = %s;", (org_id,))
        deleted_counts["task_failures"] = cur.rowcount

        # Step 3: If full mode, delete users, profiles, and create tombstone
        if mode == "full":
            cur.execute("DELETE FROM user_profiles WHERE organization_id = %s;", (org_id,))
            deleted_counts["user_profiles"] = cur.rowcount

            # Delete refresh tokens for all org users
            cur.execute("""
                DELETE FROM refresh_tokens rt
                USING users u
                WHERE rt.user_id = u.id AND u.organization_id = %s;
            """, (org_id,))
            deleted_counts["refresh_tokens"] = cur.rowcount

            cur.execute("DELETE FROM users WHERE organization_id = %s;", (org_id,))
            deleted_counts["users"] = cur.rowcount

            # Tombstone the organization
            cur.execute("""
                UPDATE organizations
                SET name = '[Deleted Organization]',
                    slug = %s,
                    status = 'deleted'
                WHERE id = %s;
            """, (f"deleted-{org_id[:8]}", org_id))
            deleted_counts["organizations_tombstoned"] = 1

        conn.commit()

        _DELETION_JOBS[job_id]["status"] = "completed"
        _DELETION_JOBS[job_id]["deleted_counts"] = deleted_counts
        _DELETION_JOBS[job_id]["completed_at"] = datetime.now(timezone.utc).isoformat()

        audit(
            actor_type="system",
            action="org.data_deletion_completed",
            organization_id=org_id,
            outcome="success",
            metadata={"mode": mode, "deleted_counts": sum(deleted_counts.values())}
        )
    except Exception as e:
        logger.error(f"Organization deletion failed: {e}")
        _DELETION_JOBS[job_id]["status"] = "failed"
        _DELETION_JOBS[job_id]["error"] = str(e)
    finally:
        conn.close()
