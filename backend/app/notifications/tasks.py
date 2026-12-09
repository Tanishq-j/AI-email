"""
Notification Celery Tasks (Spec 02b §5)
=======================================
"""

import logging
from app.queue.celery_app import celery_app
from app.queue.base import MaileoTask
from app.queue.async_bridge import run_async
from app.notifications.service import execute_alert_step, sweep_overdue_alerts_sync

logger = logging.getLogger("maileo.notifications.tasks")


@celery_app.task(
    base=MaileoTask,
    name="app.notifications.tasks.send_alert_step",
    bind=True,
    acks_late=True,
    max_retries=2,
    soft_time_limit=30,
    time_limit=45,
)
def send_alert_step(self, alert_id: str, step_index: int):
    """Executes a single alert ladder step through the async bridge."""
    logger.info(f"Executing alert {alert_id} step {step_index}")
    return run_async(execute_alert_step(alert_id, step_index))


@celery_app.task(
    base=MaileoTask,
    name="app.notifications.tasks.sweep_overdue_alerts",
    bind=True,
    acks_late=False,
    soft_time_limit=60,
    time_limit=90,
)
def sweep_overdue_alerts(self):
    """
    Sweeps alerts that remain open past their expected escalation steps.
    Reschedules hung steps if worker died mid-flight.
    """
    return sweep_overdue_alerts_sync()
