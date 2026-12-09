"""
Security & Request Middleware (Spec 05 §6.3, §7.3)
===================================================

Provides:
1. Request ID validation & propagation:
   - Validates incoming X-Request-ID header as UUID, otherwise generates a fresh UUID4.
   - Binds to current_request_id ContextVar for logging and audit correlation.
   - Returns X-Request-ID in all HTTP response headers.
2. Security headers:
   - X-Content-Type-Options: nosniff
   - Referrer-Policy: no-referrer
   - Content-Security-Policy: frame-ancestors 'none'
"""

import time
import uuid
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.logging_config import current_request_id, current_user_id

logger = logging.getLogger("maileo.http")


class SecurityAndCorrelationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 1. Resolve or generate Request ID
        incoming_id = request.headers.get("x-request-id")
        req_id = None
        if incoming_id:
            try:
                # Validate UUID format
                val = uuid.UUID(incoming_id)
                req_id = str(val)
            except ValueError:
                req_id = str(uuid.uuid4())
        else:
            req_id = str(uuid.uuid4())

        token = current_request_id.set(req_id)
        start_time = time.time()

        try:
            response: Response = await call_next(request)
        except Exception as e:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.error({
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "duration_ms": duration_ms,
                "error": str(e)
            })
            current_request_id.reset(token)
            raise e

        duration_ms = round((time.time() - start_time) * 1000, 2)

        # 2. Add Request ID header
        response.headers["X-Request-ID"] = req_id

        # 3. Add Security Headers (Spec 05 §7.3)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"

        # Log access
        if not request.url.path.startswith("/health"):
            logger.info({
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms
            })

        current_request_id.reset(token)
        return response
