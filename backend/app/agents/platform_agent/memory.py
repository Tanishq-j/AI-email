"""
Platform-Specific Raw Memory (Phase 3 Part 2.4)
=============================================

Stores ONLY raw platform facts (channel/project names, thread IDs, participants)
per the Master Plan §2.3 memory boundary. Never stores message bodies in Redis
(respecting STOP D transient Slack mode & AGENT_RULES §6.2) and never stores
project/task mapping judgments (owned exclusively by the Context Agent).
"""

import json
import logging
from typing import Any, Dict, Optional

from app.agents.platform_agent.base import PlatformInboundEvent
from app.database import get_redis_client

logger = logging.getLogger("maileo.agents.platform.memory")

PLATFORM_FACTS_TTL_SECONDS = 86400 * 7  # 7 days


def _facts_key(org_id: str, platform: str, channel_or_project: str) -> str:
    return f"platform:facts:{org_id}:{platform}:{channel_or_project}"


def store_platform_facts(org_id: Optional[str], event: PlatformInboundEvent) -> None:
    """Persist raw platform metadata (channel, thread_id, participants) in Redis."""
    if not org_id or not event.channel_or_project:
        return
    r = get_redis_client()
    if not r:
        return
    facts = {
        "platform": event.platform,
        "channel_or_project": event.channel_or_project,
        "last_thread_id": event.thread_id,
        "participants": sorted(set(p for p in event.participants if p))[:50],
        "metadata": {
            k: v for k, v in (event.raw_metadata or {}).items()
            if k in ("team_id", "channel_id", "channel_name", "project_key", "issue_key", "event_type")
        },
    }
    try:
        r.setex(
            _facts_key(org_id, event.platform, event.channel_or_project),
            PLATFORM_FACTS_TTL_SECONDS,
            json.dumps(facts),
        )
    except Exception as e:
        logger.warning("Failed to store platform facts: %s", e)


def query_platform_facts(org_id: Optional[str], platform: str, channel_or_project: str) -> Optional[Dict[str, Any]]:
    """Retrieve raw platform facts for a channel or project key."""
    if not org_id or not channel_or_project:
        return None
    r = get_redis_client()
    if not r:
        return None
    try:
        raw = r.get(_facts_key(org_id, platform, channel_or_project))
        return json.loads(raw) if raw else None
    except Exception:
        return None
