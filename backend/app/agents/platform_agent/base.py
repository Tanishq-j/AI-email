"""
Generic PlatformConnector Interface (Phase 3 Part 2.1)
======================================================

Defines the contract that every external platform integration (Slack, Jira,
and future Outlook/Telegram connectors) must implement.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.dispatch.models import HttpInstruction


@dataclass
class PlatformInboundEvent:
    """Normalized inbound event produced by a PlatformConnector."""
    platform: str
    event_type: str
    external_id: str
    thread_id: Optional[str]
    channel_or_project: str
    sender: str
    participants: List[str]
    subject: str
    body_untrusted: str
    raw_metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PreparedPlatformAction:
    """
    Drafted outbound action prepared by the Platform Agent.
    Never dispatched directly — must pass through the Main Agent's approval
    gate (`action_requests` + `dispatch_action`).
    """
    platform: str
    capability: str
    action: str
    target: str
    http: HttpInstruction
    requires_approval: bool = True


class PlatformConnector(ABC):
    """Abstract base class for all platform connectors."""

    platform_name: str = ""
    allowed_scopes: Tuple[str, ...] = ()

    @abstractmethod
    def resolve_base_url(self, connection_id: Optional[str] = None) -> str:
        """Return the base API URL for this platform/connection."""

    @abstractmethod
    def ingest_event(
        self,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> PlatformInboundEvent:
        """Normalize a webhook or polled payload into a PlatformInboundEvent."""

    @abstractmethod
    def prepare_outbound_action(
        self,
        action: str,
        params: Dict[str, Any],
    ) -> PreparedPlatformAction:
        """Prepare (draft) an outbound HttpInstruction without dispatching it."""

    @abstractmethod
    def classify_error(
        self,
        status_code: int,
        body: Any,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Classify a platform HTTP response into retry/terminal semantics."""
