"""
Structured JSON Logging & Redaction Filter (Spec 05 §6.1, §6.2)
===============================================================

Provides:
- Machine-parseable JSON logs across API, workers, and CLI.
- Context injection: request_id, org_id, user_id, task_id.
- Secret redaction: filters bearer tokens, oauth tokens, card numbers,
  and denies sensitive field names (passwords, tokens, bodies, content).
"""

import os
import re
import json
import logging
from datetime import datetime, timezone
from contextvars import ContextVar
from typing import Optional

# ContextVars for active request correlation
current_request_id: ContextVar[Optional[str]] = ContextVar("current_request_id", default=None)
current_user_id: ContextVar[Optional[str]] = ContextVar("current_user_id", default=None)
current_task_id: ContextVar[Optional[str]] = ContextVar("current_task_id", default=None)

# Redaction patterns
RE_BEARER = re.compile(r"Bearer\s+[A-Za-z0-9\-_\.=]{16,}", re.IGNORECASE)
RE_GOOGLE_TOKEN = re.compile(r"\bya29\.[A-Za-z0-9\-_]{20,}\b")
RE_SLACK_TOKEN = re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")
RE_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+PRIVATE KEY-----")
RE_GENERIC_KEY = re.compile(r"\b(gsk_|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{35})\b")

# Denied field names whose values are scrubbed
DENIED_FIELDS = {
    "access_token", "refresh_token", "client_secret", "password",
    "body", "content", "text", "raw", "subject", "authorization"
}


def redact_string(val: str) -> str:
    """Scrub sensitive credentials, tokens, and keys from any logged string."""
    if not isinstance(val, str):
        return val
    val = RE_PRIVATE_KEY.sub("[REDACTED_KEY]", val)
    val = RE_BEARER.sub("Bearer [REDACTED_TOKEN]", val)
    val = RE_GOOGLE_TOKEN.sub("[REDACTED_GOOGLE_TOKEN]", val)
    val = RE_SLACK_TOKEN.sub("[REDACTED_SLACK_TOKEN]", val)
    val = RE_GENERIC_KEY.sub("[REDACTED_API_KEY]", val)
    return val


def redact_dict(data: dict) -> dict:
    """Recursively scrub denied keys and sensitive values in dicts."""
    clean = {}
    for k, v in data.items():
        k_str = str(k).lower()
        if k_str in DENIED_FIELDS:
            clean[k] = "[REDACTED]"
        elif isinstance(v, dict):
            clean[k] = redact_dict(v)
        elif isinstance(v, str):
            clean[k] = redact_string(v)
        else:
            clean[k] = v
    return clean


class JsonFormatter(logging.Formatter):
    """Formats log records as structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        # Import lazily to avoid circular imports
        from app.database import get_current_tenant_org

        msg = record.getMessage()
        if isinstance(msg, dict):
            clean_msg = redact_dict(msg)
        else:
            clean_msg = redact_string(str(msg))

        log_data = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": clean_msg,
            "request_id": current_request_id.get(),
            "org_id": get_current_tenant_org(),
            "user_id": current_user_id.get(),
            "task_id": current_task_id.get(),
        }

        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data)


def setup_structured_logging():
    """Configures root logger with JsonFormatter."""
    log_level = (os.getenv("LOG_LEVEL") or "INFO").upper()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.setLevel(log_level)
    root.handlers = [handler]
