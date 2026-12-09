"""
Maintenance Tasks (Spec 03 §6, §7.2, §11)
=========================================

- tick_gmail_polls: Atomic claim and enqueue of due Gmail connections
- sweep_stuck_work: Garbage collector for crashed workers and hung dispatches
- worker_heartbeat: Liveness beacon with 90s TTL for superadmin status
"""

import os
import json
import logging
from datetime import datetime, timezone
import redis
from app.database import get_db_connection, get_redis_client
from app.queue.celery_app import celery_app
from app.queue.base import MaileoTask
from app.queue.tasks.ingest import poll_gmail_connection
from app.queue.tasks.pipeline import process_email
from app.queue.tasks.actions import dispatch_action

logger = logging.getLogger("maileo.queue.maintenance")

STUCK_DISPATCH_MINUTES = int((os.getenv("STUCK_DISPATCH_MINUTES") or "5"))
DEFAULT_POLL_INTERVAL = int((os.getenv("GMAIL_POLL_INTERVAL_SECONDS") or "90"))
POLL_BATCH_SIZE = int((os.getenv("GMAIL_POLL_BATCH_SIZE") or "10"))


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.maintenance.tick_gmail_polls",
    bind=True,
    acks_late=False,
    soft_time_limit=10,
    time_limit=20,
)
def tick_gmail_polls(self, batch_size: int = POLL_BATCH_SIZE, interval_seconds: int = DEFAULT_POLL_INTERVAL):
    """
    Atomically claim due Gmail connections and enqueue ingest tasks.
    Uses SKIP LOCKED so parallel ticks never claim or double-enqueue the same connection.
    """
    conn = get_db_connection()
    claimed_ids = []
    try:
        cur = conn.cursor()
        query = """
            UPDATE gmail_sync_state s
               SET next_poll_at = now() + make_interval(secs => %s * (0.8 + random() * 0.4)),
                   last_polled_at = now()
             WHERE s.connection_id IN (
                    SELECT s2.connection_id
                      FROM gmail_sync_state s2
                      JOIN platform_connections c ON c.id = s2.connection_id
                     WHERE c.status = 'active' AND s2.next_poll_at <= now()
                     ORDER BY s2.next_poll_at
                     LIMIT %s
                     FOR UPDATE OF s2 SKIP LOCKED)
            RETURNING s.connection_id;
        """
        cur.execute(query, (interval_seconds, batch_size))
        claimed_ids = [str(r[0]) for r in cur.fetchall()]
        if hasattr(conn, "commit"):
            conn.commit()
    except Exception as e:
        logger.error(f"Error ticking gmail polls: {e}")
        raise
    finally:
        conn.close()

    # Enqueue poll tasks for claimed connections
    for cid in claimed_ids:
        poll_gmail_connection.delay(cid)

    if claimed_ids:
        logger.info(f"tick_gmail_polls claimed and enqueued {len(claimed_ids)} connection(s)")
    return {"claimed_count": len(claimed_ids), "connections": claimed_ids}


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.maintenance.sweep_stuck_work",
    bind=True,
    acks_late=False,
    soft_time_limit=30,
    time_limit=60,
)
def sweep_stuck_work(self):
    """
    Sweeper running every 60s:
    1. action_requests in dispatched > STUCK_DISPATCH_MINUTES -> outcome_unknown
    2. action_requests in pending with queued_at > 5 min -> re-enqueue
    3. ingested_messages in queued > 5 min -> re-enqueue process_email
    4. ingested_messages in processing > 10 min -> reset to queued & re-enqueue
    """
    conn = get_db_connection()
    marked_unknown_count = 0
    re_enqueued_actions = 0
    re_enqueued_messages = 0

    try:
        cur = conn.cursor()

        # 1. Stuck dispatches -> outcome_unknown
        cur.execute("""
            UPDATE action_requests
               SET status = 'outcome_unknown',
                   error_code = 'OUTCOME_UNKNOWN',
                   error_detail = 'worker stopped during dispatch',
                   completed_at = now()
             WHERE status = 'dispatched'
               AND dispatched_at < now() - make_interval(mins => %s)
            RETURNING id, source_email_action_id;
        """, (STUCK_DISPATCH_MINUTES,))
        stuck_dispatches = cur.fetchall()
        marked_unknown_count = len(stuck_dispatches)

        # Update associated draft replies to send_unknown
        for req_id, email_action_id in stuck_dispatches:
            if email_action_id:
                cur.execute("""
                    UPDATE draft_replies
                       SET status = 'send_unknown'
                     WHERE email_action_id = %s AND status = 'send_queued'
                """, (email_action_id,))

        # 2. Pending action_requests with queued_at older than 5 min
        cur.execute("""
            SELECT id FROM action_requests
             WHERE status = 'pending'
               AND queued_at IS NOT NULL
               AND queued_at < now() - interval '5 minutes'
               AND (next_attempt_at IS NULL OR next_attempt_at <= now())
        """)
        pending_re_enqueue = [str(r[0]) for r in cur.fetchall()]

        # 3. Ingested messages queued > 5 min
        cur.execute("""
            SELECT connection_id, gmail_message_id FROM ingested_messages
             WHERE status = 'queued'
               AND created_at < now() - interval '5 minutes'
             LIMIT 50
        """)
        stale_queued_msgs = cur.fetchall()

        # 4. Ingested messages processing > 10 min -> reset to queued
        cur.execute("""
            UPDATE ingested_messages
               SET status = 'queued',
                   updated_at = now()
             WHERE status = 'processing'
               AND updated_at < now() - interval '10 minutes'
            RETURNING connection_id, gmail_message_id;
        """)
        hung_processing_msgs = cur.fetchall()

        if hasattr(conn, "commit"):
            conn.commit()

    except Exception as e:
        logger.error(f"Error running sweeper: {e}")
        raise
    finally:
        conn.close()

    # Re-enqueue actions
    for act_id in pending_re_enqueue:
        dispatch_action.delay(act_id)
        re_enqueued_actions += 1

    # Re-enqueue messages
    for cid, mid in stale_queued_msgs + hung_processing_msgs:
        process_email.delay(str(cid), str(mid))
        re_enqueued_messages += 1

    # Log metrics
    try:
        r = get_redis_client()
        queue_depths = {
            q: r.llen(q) for q in ["critical", "actions", "pipeline", "ingest", "maintenance"]
        }
    except Exception:
        queue_depths = {}

    logger.info(
        f"Sweeper finished: marked_unknown={marked_unknown_count}, "
        f"re_enqueued_actions={re_enqueued_actions}, "
        f"re_enqueued_messages={re_enqueued_messages}, "
        f"depths={json.dumps(queue_depths)}"
    )

    return {
        "marked_unknown": marked_unknown_count,
        "re_enqueued_actions": re_enqueued_actions,
        "re_enqueued_messages": re_enqueued_messages,
        "queue_depths": queue_depths,
    }


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.maintenance.worker_heartbeat",
    bind=True,
    acks_late=False,
    soft_time_limit=5,
    time_limit=10,
)
def worker_heartbeat(self):
    """Publish periodic worker heartbeat to Redis with 90s TTL."""
    try:
        r = get_redis_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        r.set("worker:heartbeat", now_iso, ex=90)
        return {"status": "ok", "timestamp": now_iso}
    except Exception as e:
        logger.warning(f"Failed to record worker heartbeat: {e}")
        return {"status": "error", "error": str(e)}


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.maintenance.deliberate_failure",
    bind=True,
    acks_late=False,
    max_retries=0,
)
def deliberate_failure(self, reason: str = "Deliberate test failure"):
    """Task deliberately failing with an unhandled exception for dead-letter testing."""
    raise RuntimeError(reason)
