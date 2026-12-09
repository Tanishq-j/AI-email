"""
Notification Channel Base Interface (Spec 02b §6)
=================================================
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from app.notifications.models import DeliveryResult


class NotificationChannel(ABC):
    """
    Abstract base class for all pluggable notification channels.
    All adapters run in worker/API processes with direct HTTP.
    """

    channel_name: str = "base"

    @abstractmethod
    async def send(
        self,
        contact: Dict[str, Any],
        template: Dict[str, Any],
        ctx: Dict[str, Any]
    ) -> DeliveryResult:
        """
        Sends an alert through the channel.
        Args:
            contact: Dict containing decrypted value, contact method id, label.
            template: Dict containing text, minimal_text, title, ack_url.
            ctx: Dict containing alert_id, organization_id, step_index.
        Returns:
            DeliveryResult with standardized status and error code.
        """
        pass
