"""
Custom Base Task & Observability (Spec 03 §10, §11)
===================================================

Provides MaileoTask base class for all Celery tasks:
- Contextvars propagation (request_id, org_id, user_id)
- Dead-letter logging to task_failures table on final failure
- Strict payload sanitization (identifiers only, zero content/secrets)
"""

import json
import logging
import contextvars
from typing import Any, Dict, Optional
import celery
from celery import Task
from app.database import get_db_connection

logger = logging.getLogger("maileo.queue")

ctx_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("ctx_request_id", default="")
ctx_org_id: contextvars.ContextVar[str] = contextvars.ContextVar("ctx_org_id", default="")
ctx_user_id: contextvars.ContextVar[str] = contextvars.ContextVar("ctx_user_id", default="")

SENSITIVE_KEYS = {"token", "secret", "password", "content", "body", "headers", "access_token", "refresh_token"}


def sanitize_payload(obj: Any) -> Any:
    """Sanitize args/kwargs so only identifiers and non-sensitive primitives are logged."""
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            if any(s in k.lower() for s in SENSITIVE_KEYS):
                clean[k] = "[REDACTED]"
            elif isinstance(v, (dict, list)):
                clean[k] = sanitize_payload(v)
            else:
                clean[k] = v
        return clean
    elif isinstance(obj, (list, tuple)):
        return [sanitize_payload(x) for x in obj]
    return obj


class MaileoTask(Task):
    """Base task for all Maileo async queue operations."""

    def before_start(self, task_id, args, kwargs):
        """Set contextvars from task kwargs or headers."""
        req_id = kwargs.get("request_id") or getattr(self.request, "id", "")
        org_id = kwargs.get("organization_id") or ""
        user_id = kwargs.get("user_id") or ""

        if req_id:
            ctx_request_id.set(str(req_id))
        if org_id:
            ctx_org_id.set(str(org_id))
        if user_id:
            ctx_user_id.set(str(user_id))

        q_name = getattr(self, "queue", None) or getattr(getattr(self, "request", None), "delivery_info", {}).get("routing_key", "default")
        logger.info(f"Task {self.name}[{task_id}] starting queue={q_name}")
        super().before_start(task_id, args, kwargs)

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Record dead letter in task_failures table on unhandled exception."""
        logger.error(
            f"Task {self.name}[{task_id}] failed: {type(exc).__name__}: {str(exc)[:200]}"
        )
        try:
            safe_args = sanitize_payload(args)
            safe_kwargs = sanitize_payload(kwargs)
            combined_args = {"args": safe_args, "kwargs": safe_kwargs}

            org_id = kwargs.get("organization_id")
            conn_id = kwargs.get("connection_id")
            if not conn_id and len(args) > 0 and isinstance(args[0], str) and len(args[0]) == 36:
                # Common pattern: first arg is connection_id or action_request_id
                conn_id = args[0]

            conn = get_db_connection()
            try:
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO task_failures (
                        task_name, task_id, args_json, exception_type,
                        exception_message, traceback, organization_id, connection_id
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    self.name,
                    task_id,
                    json.dumps(combined_args),
                    type(exc).__name__,
                    str(exc)[:500],
                    str(einfo)[:2000] if einfo else "",
                    org_id,
                    conn_id if conn_id and len(conn_id) == 36 else None
                ))
                if hasattr(conn, "commit"):
                    conn.commit()
            finally:
                conn.close()
        except Exception as e:
            logger.error(f"Failed to record task_failure for {task_id}: {e}")

        super().on_failure(exc, task_id, args, kwargs, einfo)
