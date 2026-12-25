"""
Celery Observability Signals (Spec 03 §11)
=========================================

Handles Celery signals for contextvars propagation, task timing,
and structured logging (identifiers only).
"""

import time
import logging
from celery.signals import task_prerun, task_postrun, task_retry
from app.queue.base import ctx_request_id, ctx_org_id, ctx_user_id

logger = logging.getLogger("maileo.queue.signals")

_task_start_times: dict[str | None, float] = {}


@task_prerun.connect
def handle_task_prerun(task_id=None, task=None, args=None, kwargs=None, **extra):
    """Signal fired immediately before task executes."""
    _task_start_times[task_id] = time.time()
    
    headers = getattr(getattr(task, "request", None), "headers", {}) or {}
    req_id = (kwargs or {}).get("request_id") or headers.get("request_id") or task_id or ""
    org_id = (kwargs or {}).get("organization_id") or headers.get("organization_id") or ""
    user_id = (kwargs or {}).get("user_id") or headers.get("user_id") or ""
    
    if req_id:
        ctx_request_id.set(str(req_id))
    if org_id:
        ctx_org_id.set(str(org_id))
    if user_id:
        ctx_user_id.set(str(user_id))
        
    q_name = getattr(task, "queue", None) or getattr(getattr(task, "request", None), "delivery_info", {}).get("routing_key", "default")
    logger.info(f"[TASK_START] task={getattr(task, 'name', 'unknown')} id={task_id} queue={q_name} req={req_id}")


@task_postrun.connect
def handle_task_postrun(task_id=None, task=None, args=None, kwargs=None, retval=None, state=None, **extra):
    """Signal fired after task completes execution."""
    start = _task_start_times.pop(task_id, None)
    duration_ms = int((time.time() - start) * 1000) if start else 0
    q_name = getattr(task, "queue", None) or getattr(getattr(task, "request", None), "delivery_info", {}).get("routing_key", "default")
    logger.info(f"[TASK_FINISH] task={getattr(task, 'name', 'unknown')} id={task_id} state={state} queue={q_name} duration_ms={duration_ms}")


@task_retry.connect
def handle_task_retry(request=None, reason=None, einfo=None, **extra):
    """Signal fired when task is scheduled for retry."""
    task_id = getattr(request, "id", "")
    task_name = getattr(request, "task", "")
    logger.warning(f"[TASK_RETRY] task={task_name} id={task_id} reason={str(reason)[:200]}")
