"""
Platform Connection Resolver and Authorization (Spec 02 §8.8)
==============================================================

Provides:
1. resolve_connection(organization_id, acting_user_id, capability) -> dict | None
2. authorize_connection_access(actor, connection, operation) -> bool
3. Flag check: ORG_LEVEL_CONNECTIONS_ENABLED
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import Optional, Dict, Any, Union
from app.database import get_db_connection

# Environment flag for organization-level connections
ORG_LEVEL_CONNECTIONS_ENABLED = (os.getenv("ORG_LEVEL_CONNECTIONS_ENABLED") or "false").lower() == "true"

VALID_CAPABILITIES = {"gmail", "calendar", "slack", "jira"}
VALID_OPERATIONS = {"read_status", "use", "connect", "disconnect", "edit_settings"}


def get_org_connections_enabled() -> bool:
    """Return whether org-level connections are enabled."""
    return (os.getenv("ORG_LEVEL_CONNECTIONS_ENABLED") or "false").lower() == "true"


def resolve_connection(
    organization_id: Union[str, Any],
    acting_user_id: Union[str, Any],
    capability: str,
    db_conn=None
) -> Optional[Dict[str, Any]]:
    """
    The only permitted way for dispatcher, escalation, or ingestion code
    to choose a connection (Spec 02 §8.8.1).

    Rules:
    - capability must be one of: gmail, calendar, slack, jira
    - gmail, calendar: acting user's own active 'google' connection that has the capability. Never anyone else's.
    - slack, jira:
        1) The organization's active scope='org' connection for that platform if one exists
        2) Otherwise, the acting user's own active scope='user' connection
        3) Otherwise None
    - A connection from another organization is NEVER returned.
    - None means the caller treats the action as 'blocked' / CREDENTIAL_NOT_CONNECTED.
    """
    if capability not in VALID_CAPABILITIES:
        return None

    close_conn = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_conn = True

    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)

        if capability in ("gmail", "calendar"):
            # Gmail & Calendar are strictly user-scoped to the acting user
            cur.execute("""
                SELECT * FROM platform_connections
                WHERE organization_id = %s
                  AND user_id = %s
                  AND scope = 'user'
                  AND platform = 'google'
                  AND status = 'active'
                  AND %s = ANY(capabilities)
                LIMIT 1
            """, (str(organization_id), str(acting_user_id), capability))
            row = cur.fetchone()
            return dict(row) if row else None

        elif capability in ("slack", "jira"):
            platform = "slack" if capability == "slack" else "jira"

            # 1) Try org-scoped connection first (if enabled or existing in DB)
            cur.execute("""
                SELECT * FROM platform_connections
                WHERE organization_id = %s
                  AND scope = 'org'
                  AND platform = %s
                  AND status = 'active'
                  AND %s = ANY(capabilities)
                LIMIT 1
            """, (str(organization_id), platform, capability))
            org_row = cur.fetchone()
            if org_row:
                return dict(org_row)

            # 2) Fallback to user-scoped connection for the acting user
            cur.execute("""
                SELECT * FROM platform_connections
                WHERE organization_id = %s
                  AND user_id = %s
                  AND scope = 'user'
                  AND platform = %s
                  AND status = 'active'
                  AND %s = ANY(capabilities)
                LIMIT 1
            """, (str(organization_id), str(acting_user_id), platform, capability))
            user_row = cur.fetchone()
            return dict(user_row) if user_row else None

        return None
    finally:
        if close_conn and db_conn:
            db_conn.close()


def authorize_connection_access(
    actor: Dict[str, Any],
    connection: Dict[str, Any],
    operation: str
) -> bool:
    """
    Authorize actor access to a connection (Spec 02 §8.8.1 item 3).
    
    Operations:
    - 'read_status'
    - 'use'
    - 'connect'
    - 'disconnect'
    - 'edit_settings'

    Rules:
    - Organizations must match (connection['organization_id'] == actor['organization_id'])
    - scope == 'user':
        allow only when connection['user_id'] == actor['user_id'] (all operations)
    - scope == 'org':
        'read_status' and 'use' are allowed for any active member of the org
        'connect', 'disconnect', 'edit_settings' require role in {'owner', 'admin'} or actor.is_superadmin
    """
    if operation not in VALID_OPERATIONS:
        return False

    actor_org_id = str(actor.get("organization_id", ""))
    conn_org_id = str(connection.get("organization_id", ""))
    if actor_org_id != conn_org_id:
        return False

    actor_user_id = str(actor.get("user_id") or actor.get("id", ""))
    conn_user_id = str(connection.get("user_id", ""))
    conn_scope = connection.get("scope", "user")

    if conn_scope == "user":
        # Strictly owner-only
        return actor_user_id == conn_user_id

    elif conn_scope == "org":
        if operation in ("read_status", "use"):
            return True
        elif operation in ("connect", "disconnect", "edit_settings"):
            role = actor.get("role", "member")
            is_superadmin = actor.get("is_superadmin", False)
            return role in ("owner", "admin") or is_superadmin

    return False
