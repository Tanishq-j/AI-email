"""
n8n package for Maileo (Spec 02)
"""
from app.n8n.client import (
    N8nClient,
    N8nError,
    N8nUnavailable,
    ensure_executor_workflow,
    get_internal_auth_credential_id,
)
from app.n8n.templates import (
    render_template,
    get_template_version,
    validate_api_path,
    validate_http_method,
)

__all__ = [
    "N8nClient",
    "N8nError",
    "N8nUnavailable",
    "ensure_executor_workflow",
    "get_internal_auth_credential_id",
    "render_template",
    "get_template_version",
    "validate_api_path",
    "validate_http_method",
]
