"""
Gmail Ingest Task (Spec 03 §6, §7)
==================================

poll_gmail_connection: Runs delta-sync against Gmail API.
For each new message, inserts ingested_messages(status='queued')
and enqueues process_email in the pipeline queue.
Does not process messages inline.
"""

import logging
import random
from app.queue.celery_app import celery_app
from app.queue.base import MaileoTask
from app.queue.async_bridge import run_async
from app.ingestion.gmail_poller import poll_gmail_for_connection

logger = logging.getLogger("maileo.queue.ingest")


@celery_app.task(
    base=MaileoTask,
    name="app.queue.tasks.ingest.poll_gmail_connection",
    bind=True,
    acks_late=True,
    max_retries=3,
    soft_time_limit=60,
    time_limit=90,
)
def poll_gmail_connection(self, connection_id: str):
    """
    Poll Gmail messages for a single connection.
    Enqueues process_email for any new messages detected.
    Retries up to 3 times with 30-300s backoff and jitter.
    """
    logger.info(f"Starting poll_gmail_connection for conn={connection_id}")
    try:
        count = run_async(poll_gmail_for_connection(connection_id, enqueue_tasks=True))
        logger.info(f"Finished poll_gmail_connection for conn={connection_id}: enqueued {count} message(s)")
        return {"connection_id": connection_id, "enqueued_count": count}
    except Exception as exc:
        # Calculate backoff between 30 and 300 seconds with jitter
        countdown = min(300, 30 * (2 ** self.request.retries)) + random.randint(1, 10)
        logger.warning(
            f"poll_gmail_connection failed for conn={connection_id} (attempt {self.request.retries + 1}/3): {exc}. "
            f"Retrying in {countdown}s"
        )
        raise self.retry(exc=exc, countdown=countdown)
