"""
Celery Application Configuration (Spec 03 §2, §3, §4, §12)
===========================================================

Central Celery setup for Maileo:
- Redis broker with priority queues (critical > actions > pipeline > ingest > maintenance)
- No result backend (all state persists in PostgreSQL)
- JSON serialization exclusively (pickle forbidden)
- Arguments carry identifiers only
- Visibility timeout: 7200s
- Configurable eager mode and rollback switches
"""

import os
from celery import Celery
from kombu import Queue

REDIS_URL = os.getenv("CELERY_BROKER_URL", (os.getenv("REDIS_URL") or "redis://localhost:6379/0"))
QUEUE_ENABLED = (os.getenv("QUEUE_ENABLED") or "true").lower() in ("true", "1", "yes")
PIPELINE_EXECUTION_MODE = (os.getenv("PIPELINE_EXECUTION_MODE") or "queue").lower()
CELERY_ALWAYS_EAGER = (os.getenv("CELERY_ALWAYS_EAGER") or "false").lower() in ("true", "1", "yes")

celery_app = Celery("maileo", broker=REDIS_URL)

celery_app.conf.update(
    # State & Serialization
    task_ignore_result=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    
    # Priority queues via Redis transport
    broker_transport_options={
        "visibility_timeout": 7200,
        "queue_order_strategy": "priority",
    },
    
    # Queues definition with priority levels
    task_queues=(
        Queue("critical", routing_key="critical.#", queue_arguments={"x-max-priority": 10}),
        Queue("actions", routing_key="actions.#", queue_arguments={"x-max-priority": 8}),
        Queue("pipeline", routing_key="pipeline.#", queue_arguments={"x-max-priority": 6}),
        Queue("ingest", routing_key="ingest.#", queue_arguments={"x-max-priority": 4}),
        Queue("maintenance", routing_key="maintenance.#", queue_arguments={"x-max-priority": 2}),
    ),
    task_default_queue="pipeline",
    
    # Task routing catalog
    task_routes={
        "app.queue.tasks.maintenance.tick_gmail_polls": {"queue": "maintenance"},
        "app.queue.tasks.maintenance.sweep_stuck_work": {"queue": "maintenance"},
        "app.queue.tasks.maintenance.worker_heartbeat": {"queue": "maintenance"},
        "app.queue.tasks.ingest.poll_gmail_connection": {"queue": "ingest"},
        "app.queue.tasks.pipeline.process_email": {"queue": "pipeline"},
        "app.queue.tasks.actions.dispatch_action": {"queue": "actions"},
    },
    
    # Celery Beat schedule (§6, §7)
    beat_schedule={
        "tick_gmail_polls": {
            "task": "app.queue.tasks.maintenance.tick_gmail_polls",
            "schedule": 20.0,
            "options": {"queue": "maintenance"},
        },
        "sweep_stuck_work": {
            "task": "app.queue.tasks.maintenance.sweep_stuck_work",
            "schedule": 60.0,
            "options": {"queue": "maintenance"},
        },
        "worker_heartbeat": {
            "task": "app.queue.tasks.maintenance.worker_heartbeat",
            "schedule": 30.0,
            "options": {"queue": "maintenance"},
        },
    },
    
    # Testing & execution mode overrides
    task_always_eager=CELERY_ALWAYS_EAGER or (PIPELINE_EXECUTION_MODE == "inline"),
    task_eager_propagates=True,
    
    # Task module imports
    imports=[
        "app.queue.tasks.ingest",
        "app.queue.tasks.pipeline",
        "app.queue.tasks.actions",
        "app.queue.tasks.maintenance",
    ],
)

# Auto-discover tasks in app.queue.tasks
celery_app.autodiscover_tasks([
    "app.queue.tasks.ingest",
    "app.queue.tasks.pipeline",
    "app.queue.tasks.actions",
    "app.queue.tasks.maintenance",
])

# Register observability signals
import app.queue.signals
