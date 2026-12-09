"""
Ingestion package for Maileo (Spec 02)
"""
from app.ingestion.service import process_incoming_email
from app.ingestion.gmail_poller import (
    poll_gmail_connection,
    start_gmail_poller,
    stop_gmail_poller,
)

__all__ = [
    "process_incoming_email",
    "poll_gmail_connection",
    "start_gmail_poller",
    "stop_gmail_poller",
]
