"""
n8n Thin Proxy Templates & Path Validation (Spec 02 §10.2, §10.4)
=================================================================

Handles:
- Template version calculation (canonical sha256 first 12 chars)
- Programmatic template rendering with placeholder substitution
- Strict path safety validation (validate_api_path)
"""

import os
import re
import json
import hashlib
from pathlib import Path
from typing import Dict, Any

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent

if (_REPO_ROOT / "n8n" / "templates").exists():
    TEMPLATES_DIR = _REPO_ROOT / "n8n" / "templates"
elif (_BACKEND_ROOT / "n8n" / "templates").exists():
    TEMPLATES_DIR = _BACKEND_ROOT / "n8n" / "templates"
else:
    TEMPLATES_DIR = _REPO_ROOT / "n8n" / "templates"
ALLOWED_PATH_PATTERN = re.compile(r"^/[a-zA-Z0-9_\-\./?=&%]+$")
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def validate_api_path(path: str) -> None:
    """
    Validate that an API path is safe and well-formed before sending to n8n (Spec 02 §10.2).
    Requires leading '/', forbids '://', '..', backslashes, control characters, and '@'.
    Raises ValueError on invalid path.
    """
    if not path or not isinstance(path, str):
        raise ValueError("API path must be a non-empty string")
    if not path.startswith("/"):
        raise ValueError(f"API path must start with '/': {path}")
    if "://" in path:
        raise ValueError(f"API path cannot contain protocol '://': {path}")
    if ".." in path:
        raise ValueError(f"API path cannot contain path traversal '..': {path}")
    if "\\" in path:
        raise ValueError(f"API path cannot contain backslashes: {path}")
    if "@" in path:
        raise ValueError(f"API path cannot contain '@': {path}")
    for ch in path:
        if ord(ch) < 32 or ord(ch) == 127:
            raise ValueError(f"API path cannot contain control characters: {path}")
    if not ALLOWED_PATH_PATTERN.match(path):
        raise ValueError(f"API path contains disallowed characters: {path}")


def validate_http_method(method: str) -> str:
    """Ensure HTTP method is in the allowed set."""
    m = method.upper()
    if m not in ALLOWED_METHODS:
        raise ValueError(f"Disallowed HTTP method: {method}")
    return m


def get_template_path(capability: str) -> Path:
    """Return path to template JSON file for the capability."""
    path = TEMPLATES_DIR / f"{capability}_executor.json"
    if not path.exists():
        raise FileNotFoundError(f"Template not found for capability '{capability}' at {path}")
    return path


def get_template_version(capability: str) -> str:
    """
    Calculate template version as the first 12 hex characters of sha256
    over the canonical (sorted keys, no whitespace) JSON of the unrendered template.
    """
    template_path = get_template_path(capability)
    with open(template_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()[:12]


def render_template(capability: str, replacements: Dict[str, str]) -> Dict[str, Any]:
    """
    Render a workflow template with exact placeholder substitution.
    Placeholders:
      __WORKFLOW_NAME__
      __WEBHOOK_PATH__
      __INTERNAL_AUTH_CRED_ID__
      __CREDENTIAL_ID__
      __BASE_URL__ (for Jira)
    """
    template_path = get_template_path(capability)
    with open(template_path, "r", encoding="utf-8") as f:
        content_str = f.read()

    # Perform placeholder substitution
    for placeholder, val in replacements.items():
        content_str = content_str.replace(placeholder, str(val))

    parsed = json.loads(content_str)

    # Verify no unrendered placeholders remain in strings
    def check_unrendered(obj):
        if isinstance(obj, str):
            if "__" in obj and any(p in obj for p in [
                "__WORKFLOW_NAME__", "__WEBHOOK_PATH__",
                "__INTERNAL_AUTH_CRED_ID__", "__CREDENTIAL_ID__", "__BASE_URL__"
            ]):
                raise ValueError(f"Unrendered placeholder remains in template: {obj}")
        elif isinstance(obj, dict):
            for v in obj.values():
                check_unrendered(v)
        elif isinstance(obj, list):
            for item in obj:
                check_unrendered(item)

    check_unrendered(parsed)
    return parsed
