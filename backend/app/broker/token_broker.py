"""
Token Broker Core (Spec 02 §9)
================================

Handles:
- Loading connection credentials with decryption
- Serialized token refresh with distributed locking (Redis/in-memory)
- Provider refresh implementations for Google and Atlassian (Jira)
- n8n credential synchronization
- Connection provisioning orchestration
- Comprehensive audit logging into credential_provisioning_log
"""

import os
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, Tuple
import httpx
import psycopg2
from psycopg2.extras import RealDictCursor

from app.database import get_db_connection
from app.broker.encryption import encrypt_token, decrypt_token
from app.broker.locks import connection_lock, BrokerBusy
from app.n8n.client import N8nClient, N8nError, ensure_executor_workflow

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")
ATLASSIAN_CLIENT_ID = os.getenv("ATLASSIAN_CLIENT_ID", "")
ATLASSIAN_CLIENT_SECRET = os.getenv("ATLASSIAN_CLIENT_SECRET", "")


class CredentialNotUsable(Exception):
    """Raised when connection is not in active state or hard expired."""
    def __init__(self, status: str):
        super().__init__(f"Connection is not usable: {status}")
        self.status = status


class CredentialRefreshFailed(Exception):
    """Raised when provider rejects refresh token (invalid_grant)."""
    pass


class TransientProviderError(Exception):
    """Raised when provider returns 5xx or network timeout during refresh."""
    pass


def load_connection(conn_id: str, db_conn=None) -> Optional[Dict[str, Any]]:
    """Fetch connection row by ID."""
    close_db = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_db = True
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM platform_connections WHERE id = %s", (str(conn_id),))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        if close_db:
            db_conn.close()


def mark_needs_reconnect(conn_id: str, reason: str, db_conn=None) -> None:
    """Transition connection to needs_reconnect."""
    close_db = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_db = True
    try:
        cur = db_conn.cursor()
        cur.execute("""
            UPDATE platform_connections
            SET status = 'needs_reconnect',
                status_detail = %s,
                updated_at = now()
            WHERE id = %s
        """, (reason, str(conn_id)))

        cur.execute("""
            INSERT INTO credential_provisioning_log (
                organization_id, connection_id, event, error_detail
            )
            SELECT organization_id, id, 'needs_reconnect', %s
            FROM platform_connections WHERE id = %s
        """, (reason, str(conn_id)))

        if hasattr(db_conn, "commit"):
            db_conn.commit()
    finally:
        if close_db:
            db_conn.close()


def log_provisioning_event(
    org_id: str,
    conn_id: str,
    event: str,
    capability: Optional[str] = None,
    n8n_cred_id: Optional[str] = None,
    n8n_wf_id: Optional[str] = None,
    error_detail: Optional[str] = None,
    db_conn=None
) -> None:
    """Log an audit event to credential_provisioning_log."""
    close_db = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_db = True
    try:
        cur = db_conn.cursor()
        cur.execute("""
            INSERT INTO credential_provisioning_log (
                organization_id, connection_id, capability, event,
                n8n_credential_id, n8n_workflow_id, error_detail
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (str(org_id), str(conn_id), capability, event, n8n_cred_id, n8n_wf_id, error_detail))
        if hasattr(db_conn, "commit"):
            db_conn.commit()
    finally:
        if close_db:
            db_conn.close()


async def refresh_google_tokens(refresh_token: str) -> Dict[str, Any]:
    """Exchange Google refresh token for a new access token."""
    url = "https://oauth2.googleapis.com/token"
    payload = {
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            res = await client.post(url, data=payload)
        except httpx.RequestError as e:
            raise TransientProviderError(f"Network error refreshing Google token: {e}")

    if res.status_code in (400, 401):
        # invalid_grant or revoked
        raise CredentialRefreshFailed(f"Google refresh rejected: {res.status_code} {res.text}")
    elif res.status_code >= 500:
        raise TransientProviderError(f"Google 5xx during refresh: {res.status_code}")
    elif res.status_code != 200:
        raise CredentialRefreshFailed(f"Unexpected Google token response: {res.status_code}")

    data = res.json()
    return {
        "access_token": data["access_token"],
        "expires_in": data.get("expires_in", 3600),
        "refresh_token": data.get("refresh_token") # Usually None unless re-prompted
    }


async def refresh_atlassian_tokens(refresh_token: str) -> Dict[str, Any]:
    """Exchange Atlassian (Jira) refresh token for new access and rotating refresh token."""
    url = "https://auth.atlassian.com/oauth/token"
    payload = {
        "grant_type": "refresh_token",
        "client_id": ATLASSIAN_CLIENT_ID,
        "client_secret": ATLASSIAN_CLIENT_SECRET,
        "refresh_token": refresh_token,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            res = await client.post(url, json=payload)
        except httpx.RequestError as e:
            raise TransientProviderError(f"Network error refreshing Atlassian token: {e}")

    if res.status_code in (400, 401):
        raise CredentialRefreshFailed(f"Atlassian refresh rejected: {res.status_code} {res.text}")
    elif res.status_code >= 500:
        raise TransientProviderError(f"Atlassian 5xx during refresh: {res.status_code}")
    elif res.status_code != 200:
        raise CredentialRefreshFailed(f"Unexpected Atlassian token response: {res.status_code}")

    data = res.json()
    return {
        "access_token": data["access_token"],
        "expires_in": data.get("expires_in", 3600),
        "refresh_token": data.get("refresh_token") # Atlassian rotates refresh tokens!
    }


async def get_valid_access_token(conn_id: str, min_ttl: int = 300, force: bool = False) -> str:
    """
    Retrieve a valid access token for a connection (Spec 02 §9.2).
    Refreshes expired or expiring tokens serialized with a distributed lock.
    """
    conn = load_connection(conn_id)
    if not conn:
        raise CredentialNotUsable("not_found")

    if conn["status"] != "active":
        raise CredentialNotUsable(conn["status"])

    now = datetime.now(timezone.utc)

    # Check hard expiry (e.g. Google Testing mode 7-day expiry)
    if conn.get("refresh_token_hard_expiry_at") and now >= conn["refresh_token_hard_expiry_at"]:
        mark_needs_reconnect(conn_id, "provider_hard_expiry")
        raise CredentialNotUsable("needs_reconnect")

    # Slack bot token has no expiry
    if conn.get("access_token_expires_at") is None and not force:
        return decrypt_token(conn["encrypted_access_token"])

    # Fresh token check
    if not force and conn.get("access_token_expires_at"):
        expires_at = conn["access_token_expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at - now > timedelta(seconds=min_ttl):
            return decrypt_token(conn["encrypted_access_token"])

    # Must refresh under lock
    lock_key = f"lock:conn:{conn_id}:refresh"
    async with connection_lock(lock_key, ttl=30, wait=15):
        # Reload after acquiring lock
        conn = load_connection(conn_id)
        if not force and conn.get("access_token_expires_at"):
            expires_at = conn["access_token_expires_at"]
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at - now > timedelta(seconds=min_ttl):
                return decrypt_token(conn["encrypted_access_token"])

        # Perform refresh
        platform = conn["platform"]
        refresh_token = decrypt_token(conn.get("encrypted_refresh_token"))
        if not refresh_token:
            if platform == "slack":
                return decrypt_token(conn["encrypted_access_token"])
            mark_needs_reconnect(conn_id, "no_refresh_token")
            raise CredentialNotUsable("needs_reconnect")

        try:
            if platform == "google":
                new_tokens = await refresh_google_tokens(refresh_token)
            elif platform == "jira":
                new_tokens = await refresh_atlassian_tokens(refresh_token)
            else:
                raise ValueError(f"Unsupported refresh platform: {platform}")
        except CredentialRefreshFailed:
            mark_needs_reconnect(conn_id, "invalid_grant")
            log_provisioning_event(conn["organization_id"], conn_id, "refresh_failed", error_detail="invalid_grant")
            raise
        except TransientProviderError:
            raise

        # Atomic update of new tokens
        new_access_enc = encrypt_token(new_tokens["access_token"])
        new_expires_at = datetime.now(timezone.utc) + timedelta(seconds=new_tokens.get("expires_in", 3600))
        new_refresh_enc = encrypt_token(new_tokens["refresh_token"]) if new_tokens.get("refresh_token") else None

        db_conn = get_db_connection()
        try:
            cur = db_conn.cursor()
            if new_refresh_enc is not None:
                # Rotated refresh token update (e.g. Jira)
                cur.execute("""
                    UPDATE platform_connections
                    SET encrypted_access_token = %s,
                        encrypted_refresh_token = %s,
                        access_token_expires_at = %s,
                        last_refreshed_at = now(),
                        updated_at = now()
                    WHERE id = %s
                """, (new_access_enc, new_refresh_enc, new_expires_at, str(conn_id)))
            else:
                cur.execute("""
                    UPDATE platform_connections
                    SET encrypted_access_token = %s,
                        access_token_expires_at = %s,
                        last_refreshed_at = now(),
                        updated_at = now()
                    WHERE id = %s
                """, (new_access_enc, new_expires_at, str(conn_id)))

            cur.execute("""
                INSERT INTO credential_provisioning_log (
                    organization_id, connection_id, event
                ) VALUES (%s, %s, 'refreshed')
            """, (str(conn["organization_id"]), str(conn_id)))

            if hasattr(db_conn, "commit"):
                db_conn.commit()
        finally:
            db_conn.close()

        return new_tokens["access_token"]


def ensure_n8n_credential_synced(
    conn: Dict[str, Any],
    access_token: str,
    n8n_client: Optional[N8nClient] = None,
    db_conn=None
) -> str:
    """
    Ensure the access token is synchronized into n8n as an httpHeaderAuth credential (Spec 02 §9.3).
    Returns n8n_credential_id.
    """
    client = n8n_client or N8nClient()
    conn_id = str(conn["id"])
    org_id = str(conn["organization_id"])
    platform = conn["platform"]

    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()[:16]
    cred_id = conn.get("n8n_credential_id")
    synced_hash = conn.get("n8n_synced_token_hash")

    close_db = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_db = True

    try:
        cur = db_conn.cursor()
        cred_name = f"maileo-{conn_id}-{platform}"
        cred_data = {
            "name": "Authorization",
            "value": f"Bearer {access_token}"
        }

        if not cred_id:
            # Create brand new credential in n8n
            new_cred_id = client.create_credential("httpHeaderAuth", cred_name, cred_data)
            cur.execute("""
                UPDATE platform_connections
                SET n8n_credential_id = %s,
                    n8n_synced_token_hash = %s,
                    n8n_credential_synced_at = now(),
                    updated_at = now()
                WHERE id = %s
            """, (new_cred_id, token_hash, conn_id))

            cur.execute("""
                INSERT INTO credential_provisioning_log (
                    organization_id, connection_id, event, n8n_credential_id
                ) VALUES (%s, %s, 'credential_created', %s)
            """, (org_id, conn_id, new_cred_id))

            if hasattr(db_conn, "commit"):
                db_conn.commit()
            return new_cred_id

        elif token_hash != synced_hash:
            # Hash changed -> update credential in n8n
            try:
                client.update_credential(cred_id, cred_name, cred_data)
            except N8nError as e:
                if e.status_code == 404:
                    # Recreate if deleted in n8n
                    cred_id = client.create_credential("httpHeaderAuth", cred_name, cred_data)
                else:
                    raise

            cur.execute("""
                UPDATE platform_connections
                SET n8n_credential_id = %s,
                    n8n_synced_token_hash = %s,
                    n8n_credential_synced_at = now(),
                    updated_at = now()
                WHERE id = %s
            """, (cred_id, token_hash, conn_id))

            cur.execute("""
                INSERT INTO credential_provisioning_log (
                    organization_id, connection_id, event, n8n_credential_id
                ) VALUES (%s, %s, 'credential_synced', %s)
            """, (org_id, conn_id, cred_id))

            if hasattr(db_conn, "commit"):
                db_conn.commit()
            return cred_id

        return cred_id
    finally:
        if close_db:
            db_conn.close()


async def provision_connection(
    conn: Dict[str, Any],
    n8n_client: Optional[N8nClient] = None,
    db_conn=None
) -> bool:
    """
    Provision n8n credential and thin proxy executor workflows for connection (Spec 02 §9.4).
    Idempotent. Safe to retry.
    """
    client = n8n_client or N8nClient()
    conn_id = str(conn["id"])
    org_id = str(conn["organization_id"])
    close_db = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_db = True

    try:
        cur = db_conn.cursor()

        # When using direct executor, n8n provisioning is a complete no-op (Spec 07 §6.3)
        if (os.getenv("EXECUTOR_BACKEND") or "direct").lower() == "direct":
            cur.execute("""
                UPDATE platform_connections
                SET status = 'active',
                    status_detail = NULL,
                    updated_at = now()
                WHERE id = %s AND status IN ('pending', 'error')
            """, (conn_id,))
            if hasattr(db_conn, "commit"):
                db_conn.commit()
            return True

        # 1. Ensure valid access token & sync credential
        token = await get_valid_access_token(conn_id)
        cred_id = ensure_n8n_credential_synced(conn, token, client, db_conn)
        conn["n8n_credential_id"] = cred_id

        # 2. Provision executor workflow for each granted capability
        capabilities = conn.get("capabilities", [])
        for cap in capabilities:
            if cap == "jira":
                # Jira executor needs cloud_id; if not chosen yet, leave for settings save
                if not conn.get("settings", {}).get("cloud_id"):
                    continue
            ensure_executor_workflow(conn, cap, client, db_conn)

        # 3. If everything succeeded and was pending/error, set to active
        cur.execute("""
            UPDATE platform_connections
            SET status = 'active',
                status_detail = NULL,
                updated_at = now()
            WHERE id = %s AND status IN ('pending', 'error')
        """, (conn_id,))

        if hasattr(db_conn, "commit"):
            db_conn.commit()
        return True

    except Exception as e:
        cur.execute("""
            UPDATE platform_connections
            SET status = 'error',
                status_detail = %s,
                updated_at = now()
            WHERE id = %s
        """, (str(e)[:250], conn_id))
        cur.execute("""
            INSERT INTO credential_provisioning_log (
                organization_id, connection_id, event, error_detail
            ) VALUES (%s, %s, 'provision_failed', %s)
        """, (org_id, conn_id, str(e)[:250]))
        if hasattr(db_conn, "commit"):
            db_conn.commit()
        raise
    finally:
        if close_db:
            db_conn.close()
