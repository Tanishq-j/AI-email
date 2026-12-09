"""
Notification Channel Models & Error Codes (Spec 02b §6)
======================================================
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class DeliveryResult(BaseModel):
    status: str  # 'sent', 'delivered', 'failed', 'blocked', 'outcome_unknown', 'skipped'
    provider_ref: Optional[str] = None
    error_code: Optional[str] = None  # Standardized error code
    error_detail: Optional[str] = None


# Standardized Error Codes (Spec 02b §6)
ERROR_RATE_LIMITED = "RATE_LIMITED"
ERROR_INVALID_RECIPIENT = "INVALID_RECIPIENT"
ERROR_RECIPIENT_BLOCKED = "RECIPIENT_BLOCKED"
ERROR_TRIAL_RESTRICTED = "TRIAL_RESTRICTED"
ERROR_INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
ERROR_PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
ERROR_UNKNOWN = "UNKNOWN"
