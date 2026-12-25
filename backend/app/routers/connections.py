"""
Platform Connections Router (Spec 02 §8, §14, §16)
===================================================

Provides OAuth endpoints, direct path metadata endpoints,
disconnect, settings, and provisioning retry.
Strictly enforces cross-user and cross-org isolation (returning 404).
Never returns or leaks plaintext tokens.
"""

import os
import secrets
import hashlib
import base64
import urllib.parse
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List
import httpx
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.database import get_db_connection
from app.broker.encryption import encrypt_token, decrypt_token
from app.broker.state_store import save_oauth_state, pop_oauth_state
from app.broker.token_broker import (
    load_connection,
    provision_connection,
    get_valid_access_token,
    log_provisioning_event,
)
from app.connections.resolver import (
    authorize_connection_access,
    get_org_connections_enabled,
    ORG_LEVEL_CONNECTIONS_ENABLED,
)

router = APIRouter(prefix="/api/v1", tags=["connections"])

APP_BASE_URL = (os.getenv("APP_BASE_URL") or "http://localhost:8000").rstrip("/")
FRONTEND_URL = (os.getenv("FRONTEND_URL") or "http://localhost:5173").rstrip("/")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")
GOOGLE_PUBLISHING_MODE = (os.getenv("GOOGLE_OAUTH_PUBLISHING_MODE") or "production_unverified")

SLACK_CLIENT_ID = os.getenv("SLACK_CLIENT_ID", "")
SLACK_CLIENT_SECRET = os.getenv("SLACK_CLIENT_SECRET", "")

ATLASSIAN_CLIENT_ID = os.getenv("ATLASSIAN_CLIENT_ID", "")
ATLASSIAN_CLIENT_SECRET = os.getenv("ATLASSIAN_CLIENT_SECRET", "")

MAX_ACTIVE_GOOGLE_CONNECTIONS = int((os.getenv("MAX_ACTIVE_GOOGLE_CONNECTIONS") or "15"))


class AuthorizeRequest(BaseModel):
    scope: str = "user"


class ConnectionSettingsUpdate(BaseModel):
    settings: Dict[str, Any]


class ActionResolveRequest(BaseModel):
    resolution: str  # 'mark_succeeded' or 'retry'


def _build_redirect_uri(platform: str) -> str:
    return f"{APP_BASE_URL}/api/v1/oauth/callback/{platform}"


# ── 1. POST /connections/{platform}/authorize ─────────────────────────────

@router.post("/connections/{platform}/authorize")
async def start_oauth_authorize(
    platform: str,
    req: AuthorizeRequest = AuthorizeRequest(),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    if platform not in ("google", "slack", "jira"):
        raise HTTPException(status_code=400, detail="Unsupported platform")

    if req.scope == "org" and not get_org_connections_enabled():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="ORG_SCOPE_NOT_ENABLED"
        )

    user_id = str(current_user.get("user_id") or current_user.get("id"))
    org_id = str(current_user.get("organization_id"))

    # Capacity guard for Google connections
    if platform == "google":
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT count(*) FROM platform_connections
                WHERE platform = 'google' AND status = 'active'
            """)
            active_count = cur.fetchone()[0]
            # Check if this user already has a connection (reconnects are exempt)
            cur.execute("""
                SELECT id FROM platform_connections
                WHERE user_id = %s AND platform = 'google' AND status <> 'revoked'
            """, (user_id,))
            has_existing = cur.fetchone() is not None
            if active_count >= MAX_ACTIVE_GOOGLE_CONNECTIONS and not has_existing:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Capacity reached for Google connections demo"
                )
        finally:
            conn.close()

    state = secrets.token_urlsafe(32)
    redirect_uri = _build_redirect_uri(platform)
    state_payload = {
        "user_id": user_id,
        "organization_id": org_id,
        "platform": platform,
        "scope": req.scope,
    }

    if platform == "google":
        # Generate PKCE verifier and challenge
        verifier = secrets.token_urlsafe(48)
        state_payload["pkce_verifier"] = verifier
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")

        scopes = [
            "openid",
            "email",
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/calendar.freebusy",
        ]
        params = {
            "response_type": "code",
            "client_id": GOOGLE_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "scope": " ".join(scopes),
            "state": state,
            "access_type": "offline",
            "prompt": "consent",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "login_hint": current_user.get("email", ""),
        }
        auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"

    elif platform == "slack":
        scopes = [
            "chat:write",
            "channels:read",
            "channels:join",
            "channels:history",
            "groups:read",
            "groups:history",
            "users:read",
            "team:read",
        ]
        params = {
            "client_id": SLACK_CLIENT_ID,
            "scope": ",".join(scopes),
            "redirect_uri": redirect_uri,
            "state": state,
        }
        auth_url = f"https://slack.com/oauth/v2/authorize?{urllib.parse.urlencode(params)}"

    elif platform == "jira":
        scopes = [
            "read:jira-work",
            "write:jira-work",
            "read:jira-user",
            "read:me",
            "manage:jira-webhook",
            "offline_access",
        ]
        params = {
            "audience": "api.atlassian.com",
            "client_id": ATLASSIAN_CLIENT_ID,
            "scope": " ".join(scopes),
            "redirect_uri": redirect_uri,
            "state": state,
            "response_type": "code",
            "prompt": "consent",
        }
        auth_url = f"https://auth.atlassian.com/authorize?{urllib.parse.urlencode(params)}"

    save_oauth_state(state, state_payload, ttl_seconds=600)
    return {"authorize_url": auth_url}


# ── 2. GET /oauth/callback/{platform} ──────────────────────────────────────

@router.get("/oauth/callback/{platform}")
async def oauth_callback(
    platform: str,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    if error:
        return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error={error}&platform={platform}")

    if not state or not code:
        return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=invalid_state")

    # Atomic retrieval and consumption of state
    state_data = pop_oauth_state(state)
    if not state_data or state_data.get("platform") != platform:
        return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=invalid_state")

    user_id = state_data["user_id"]
    org_id = state_data["organization_id"]
    conn_scope = state_data.get("scope", "user")
    redirect_uri = _build_redirect_uri(platform)

    # Re-verify that user is still active
    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT status FROM users WHERE id = %s", (user_id,))
        u = cur.fetchone()
        if not u or u["status"] != "active":
            return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=user_inactive")

        if platform == "google":
            verifier = state_data.get("pkce_verifier")
            token_url = "https://oauth2.googleapis.com/token"
            data = {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(token_url, data=data)
            if res.status_code != 200:
                return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=token_exchange_failed")

            token_data = res.json()
            access_token = token_data["access_token"]
            refresh_token = token_data.get("refresh_token")
            expires_in = token_data.get("expires_in", 3600)
            granted_scope_str = token_data.get("scope", "")
            granted_scopes = granted_scope_str.split(" ")

            # Fetch account identity
            async with httpx.AsyncClient(timeout=10.0) as client:
                userinfo_res = await client.get(
                    "https://openidconnect.googleapis.com/v1/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
            userinfo = userinfo_res.json() if userinfo_res.status_code == 200 else {}
            ext_account_id = userinfo.get("sub", "")
            ext_account_label = userinfo.get("email", "")

            # Granular consent evaluation (§8.2.4)
            capabilities = []
            has_gmail = ("https://www.googleapis.com/auth/gmail.readonly" in granted_scopes and
                         "https://www.googleapis.com/auth/gmail.send" in granted_scopes)
            has_calendar = ("https://www.googleapis.com/auth/calendar.events" in granted_scopes and
                            "https://www.googleapis.com/auth/calendar.freebusy" in granted_scopes)

            if has_gmail:
                capabilities.append("gmail")
            if has_calendar:
                capabilities.append("calendar")

            if not capabilities:
                return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=no_permissions_granted")

            # Hard expiry calculation
            now = datetime.now(timezone.utc)
            hard_expiry = None
            if GOOGLE_PUBLISHING_MODE == "testing":
                hard_expiry = now + timedelta(days=7)

            access_expires_at = now + timedelta(seconds=expires_in)

            # Upsert into platform_connections
            cur.execute("""
                INSERT INTO platform_connections (
                    organization_id, user_id, scope, platform, external_account_id,
                    external_account_label, capabilities, scopes_granted,
                    encrypted_access_token, encrypted_refresh_token,
                    access_token_expires_at, consent_granted_at,
                    refresh_token_hard_expiry_at, status, updated_at
                ) VALUES (
                    %s, %s, 'user', 'google', %s,
                    %s, %s, %s,
                    %s, %s,
                    %s, now(),
                    %s, 'active', now()
                )
                ON CONFLICT (user_id, platform) WHERE scope = 'user' AND status <> 'revoked'
                DO UPDATE SET
                    external_account_id = EXCLUDED.external_account_id,
                    external_account_label = EXCLUDED.external_account_label,
                    capabilities = EXCLUDED.capabilities,
                    scopes_granted = EXCLUDED.scopes_granted,
                    encrypted_access_token = EXCLUDED.encrypted_access_token,
                    encrypted_refresh_token = COALESCE(EXCLUDED.encrypted_refresh_token, platform_connections.encrypted_refresh_token),
                    access_token_expires_at = EXCLUDED.access_token_expires_at,
                    consent_granted_at = now(),
                    refresh_token_hard_expiry_at = EXCLUDED.refresh_token_hard_expiry_at,
                    status = 'active',
                    status_detail = NULL,
                    updated_at = now()
                RETURNING *
            """, (
                org_id, user_id, ext_account_id, ext_account_label,
                capabilities, granted_scopes,
                encrypt_token(access_token), encrypt_token(refresh_token) if refresh_token else None,
                access_expires_at, hard_expiry
            ))
            conn_row = dict(cur.fetchone())

            # Gmail bootstrap: history_id (§8.2.6)
            if "gmail" in capabilities:
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        prof_res = await client.get(
                            "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                            headers={"Authorization": f"Bearer {access_token}"}
                        )
                    if prof_res.status_code == 200:
                        hist_id = prof_res.json().get("historyId")
                        cur.execute("""
                            INSERT INTO gmail_sync_state (connection_id, organization_id, history_id)
                            VALUES (%s, %s, %s)
                            ON CONFLICT (connection_id) DO UPDATE SET history_id = EXCLUDED.history_id
                        """, (conn_row["id"], org_id, hist_id))
                except Exception as e:
                    print(f"Gmail profile fetch warning: {e}")

            cur.execute("""
                INSERT INTO credential_provisioning_log (organization_id, connection_id, capability, event)
                VALUES (%s, %s, NULL, 'connected')
            """, (org_id, conn_row["id"]))
            db_conn.commit()

            # Provision n8n artifacts
            try:
                await provision_connection(conn_row, db_conn=db_conn)
            except Exception as e:
                print(f"Warning: Provisioning error on connect: {e}")

            return RedirectResponse(f"{FRONTEND_URL}/settings/connections?connected=google")

        elif platform == "slack":
            token_url = "https://slack.com/api/oauth.v2.access"
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(token_url, data={
                    "client_id": SLACK_CLIENT_ID,
                    "client_secret": SLACK_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": redirect_uri,
                })
            slack_data = res.json()
            if not slack_data.get("ok"):
                return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=slack_auth_failed")

            bot_token = slack_data.get("access_token")
            team_id = slack_data.get("team", {}).get("id")
            team_name = slack_data.get("team", {}).get("name")
            bot_user_id = slack_data.get("bot_user_id")
            authed_user_id = slack_data.get("authed_user", {}).get("id")
            scopes_granted = slack_data.get("scope", "").split(",")

            # Check Slack workspace uniqueness across system (uq_conn_slack_team)
            cur.execute("""
                SELECT id, user_id FROM platform_connections
                WHERE platform = 'slack' AND external_account_id = %s AND status <> 'revoked'
            """, (team_id,))
            existing_team = cur.fetchone()
            if existing_team and str(existing_team["user_id"]) != str(user_id):
                return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=slack_workspace_already_connected")

            settings = {
                "bot_user_id": bot_user_id,
                "authed_user_id": authed_user_id,
            }

            cur.execute("""
                INSERT INTO platform_connections (
                    organization_id, user_id, scope, platform, external_account_id,
                    external_account_label, capabilities, scopes_granted,
                    encrypted_access_token, encrypted_refresh_token,
                    access_token_expires_at, consent_granted_at, settings,
                    status, updated_at
                ) VALUES (
                    %s, %s, %s, 'slack', %s,
                    %s, ARRAY['slack'], %s,
                    %s, NULL,
                    NULL, now(), %s,
                    'active', now()
                )
                ON CONFLICT (user_id, platform) WHERE scope = 'user' AND status <> 'revoked'
                DO UPDATE SET
                    external_account_id = EXCLUDED.external_account_id,
                    external_account_label = EXCLUDED.external_account_label,
                    scopes_granted = EXCLUDED.scopes_granted,
                    encrypted_access_token = EXCLUDED.encrypted_access_token,
                    consent_granted_at = now(),
                    settings = platform_connections.settings || EXCLUDED.settings,
                    status = 'active',
                    status_detail = NULL,
                    updated_at = now()
                RETURNING *
            """, (
                org_id, user_id, conn_scope, team_id,
                team_name, scopes_granted,
                encrypt_token(bot_token), psycopg2.extras.Json(settings)
            ))
            conn_row = dict(cur.fetchone())

            cur.execute("""
                INSERT INTO credential_provisioning_log (organization_id, connection_id, capability, event)
                VALUES (%s, %s, 'slack', 'connected')
            """, (org_id, conn_row["id"]))
            db_conn.commit()

            try:
                await provision_connection(conn_row, db_conn=db_conn)
            except Exception as e:
                print(f"Warning: Provisioning error on slack connect: {e}")

            return RedirectResponse(f"{FRONTEND_URL}/settings/connections?connected=slack")

        elif platform == "jira":
            token_url = "https://auth.atlassian.com/oauth/token"
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(token_url, json={
                    "grant_type": "authorization_code",
                    "client_id": ATLASSIAN_CLIENT_ID,
                    "client_secret": ATLASSIAN_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": redirect_uri,
                })
            if res.status_code != 200:
                return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=jira_auth_failed")

            jira_tokens = res.json()
            access_token = jira_tokens["access_token"]
            refresh_token = jira_tokens.get("refresh_token")
            expires_in = jira_tokens.get("expires_in", 3600)
            scopes_granted = jira_tokens.get("scope", "").split(" ")
            access_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

            # Query accessible resources
            async with httpx.AsyncClient(timeout=10.0) as client:
                res_resources = await client.get(
                    "https://api.atlassian.com/oauth/token/accessible-resources",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
            sites = res_resources.json() if res_resources.status_code == 200 else []

            if not sites:
                return RedirectResponse(f"{FRONTEND_URL}/settings/connections?error=no_jira_site")

            # Query user identity
            async with httpx.AsyncClient(timeout=10.0) as client:
                res_me = await client.get(
                    "https://api.atlassian.com/me",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
            me_data = res_me.json() if res_me.status_code == 200 else {}
            ext_account_id = me_data.get("account_id", "")

            settings = {}
            status_val = "active"
            ext_account_label = sites[0].get("url", "")

            if len(sites) == 1:
                settings["cloud_id"] = sites[0]["id"]
                settings["site_url"] = sites[0]["url"]
            else:
                # Multiple sites -> user must pick one in settings
                settings["available_sites"] = [{"id": s["id"], "name": s.get("name"), "url": s.get("url")} for s in sites]
                status_val = "pending"

            cur.execute("""
                INSERT INTO platform_connections (
                    organization_id, user_id, scope, platform, external_account_id,
                    external_account_label, capabilities, scopes_granted,
                    encrypted_access_token, encrypted_refresh_token,
                    access_token_expires_at, consent_granted_at, settings,
                    status, updated_at
                ) VALUES (
                    %s, %s, %s, 'jira', %s,
                    %s, ARRAY['jira'], %s,
                    %s, %s,
                    %s, now(), %s,
                    %s, now()
                )
                ON CONFLICT (user_id, platform) WHERE scope = 'user' AND status <> 'revoked'
                DO UPDATE SET
                    external_account_id = EXCLUDED.external_account_id,
                    external_account_label = EXCLUDED.external_account_label,
                    scopes_granted = EXCLUDED.scopes_granted,
                    encrypted_access_token = EXCLUDED.encrypted_access_token,
                    encrypted_refresh_token = EXCLUDED.encrypted_refresh_token,
                    access_token_expires_at = EXCLUDED.access_token_expires_at,
                    consent_granted_at = now(),
                    settings = platform_connections.settings || EXCLUDED.settings,
                    status = EXCLUDED.status,
                    status_detail = NULL,
                    updated_at = now()
                RETURNING *
            """, (
                org_id, user_id, conn_scope, ext_account_id,
                ext_account_label, scopes_granted,
                encrypt_token(access_token), encrypt_token(refresh_token),
                access_expires_at, psycopg2.extras.Json(settings),
                status_val
            ))
            conn_row = dict(cur.fetchone())

            cur.execute("""
                INSERT INTO credential_provisioning_log (organization_id, connection_id, capability, event)
                VALUES (%s, %s, 'jira', 'connected')
            """, (org_id, conn_row["id"]))
            db_conn.commit()

            if status_val == "active":
                try:
                    await provision_connection(conn_row, db_conn=db_conn)
                except Exception as e:
                    print(f"Warning: Provisioning error on jira connect: {e}")

            return RedirectResponse(f"{FRONTEND_URL}/settings/connections?connected=jira")

    finally:
        db_conn.close()


# ── 3. GET /connections ───────────────────────────────────────────────────

@router.get("/connections")
async def list_connections(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Return all connections belonging to the caller. Plaintext tokens NEVER returned."""
    user_id = str(current_user.get("user_id") or current_user.get("id"))
    org_id = str(current_user.get("organization_id"))

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id, organization_id, user_id, scope, platform,
                   external_account_id, external_account_label,
                   capabilities, scopes_granted, access_token_expires_at,
                   consent_granted_at, refresh_token_hard_expiry_at,
                   settings, status, status_detail, last_refreshed_at,
                   created_at, updated_at
            FROM platform_connections
            WHERE organization_id = %s AND user_id = %s AND status <> 'revoked'
            ORDER BY created_at DESC
        """, (org_id, user_id))
        rows = [dict(r) for r in cur.fetchall()]

        # Attach Gmail last sync info if available
        for r in rows:
            if "gmail" in r["capabilities"]:
                cur.execute("""
                    SELECT last_polled_at, last_success_at, consecutive_failures, last_error
                    FROM gmail_sync_state WHERE connection_id = %s
                """, (r["id"],))
                sync_info = cur.fetchone()
                r["sync_state"] = dict(sync_info) if sync_info else None
        return rows
    finally:
        conn.close()


# ── 4. POST /connections/{id}/disconnect ──────────────────────────────────

@router.post("/connections/{id}/disconnect")
async def disconnect_connection(
    id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    conn_dict = load_connection(id)
    if not conn_dict:
        raise HTTPException(status_code=404, detail="Connection not found")

    if not authorize_connection_access(current_user, conn_dict, "disconnect"):
        raise HTTPException(status_code=404, detail="Connection not found")

    platform = conn_dict["platform"]
    org_id = conn_dict["organization_id"]

    # 1. Best-effort provider revocation
    try:
        raw_token = decrypt_token(conn_dict.get("encrypted_access_token"))
        if raw_token:
            async with httpx.AsyncClient(timeout=5.0) as client:
                if platform == "google":
                    await client.post("https://oauth2.googleapis.com/revoke", params={"token": raw_token})
                elif platform == "slack":
                    await client.post("https://slack.com/api/auth.revoke", headers={"Authorization": f"Bearer {raw_token}"})
    except Exception as e:
        print(f"Warning: Best effort revocation failed: {e}")

    # 2. Cleanup local DB records
    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("DELETE FROM provisioned_workflows WHERE connection_id = %s", (id,))

        # 3. Null tokens, revoke, cleanup sync state, block pending actions
        cur.execute("""
            UPDATE platform_connections
            SET status = 'revoked',
                encrypted_access_token = NULL,
                encrypted_refresh_token = NULL,
                n8n_credential_id = NULL,
                updated_at = now()
            WHERE id = %s
        """, (id,))

        cur.execute("DELETE FROM gmail_sync_state WHERE connection_id = %s", (id,))
        cur.execute("""
            UPDATE action_requests
            SET status = 'blocked', error_code = 'CREDENTIAL_NOT_CONNECTED', completed_at = now()
            WHERE connection_id = %s AND status IN ('pending', 'dispatched')
        """, (id,))

        cur.execute("""
            INSERT INTO credential_provisioning_log (organization_id, connection_id, event)
            VALUES (%s, %s, 'disconnected')
        """, (org_id, id))

        db_conn.commit()
    finally:
        db_conn.close()

    return {"success": True, "status": "revoked"}


# ── 5. POST /connections/{id}/retry-provisioning ──────────────────────────

@router.post("/connections/{id}/retry-provisioning")
async def retry_provisioning(
    id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    conn_dict = load_connection(id)
    if not conn_dict:
        raise HTTPException(status_code=404, detail="Connection not found")

    if not authorize_connection_access(current_user, conn_dict, "edit_settings"):
        raise HTTPException(status_code=404, detail="Connection not found")

    try:
        await provision_connection(conn_dict)
        return {"success": True, "status": "active"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Provisioning retry failed: {str(e)[:200]}")


# ── 5b. POST /connections/{id}/test (Spec 02 §8.8, §14) ────────────────────

class ConnectionTestRequest(BaseModel):
    channel_id: Optional[str] = None


@router.post("/connections/{id}/test")
async def test_connection(
    id: str,
    body: Optional[ConnectionTestRequest] = Body(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Test connection validity and connectivity against the external provider.
    Requires authorize_connection_access(current_user, conn_dict, 'use').
    """
    conn_dict = load_connection(id)
    if not conn_dict:
        raise HTTPException(status_code=404, detail="Connection not found")

    if not authorize_connection_access(current_user, conn_dict, "use"):
        raise HTTPException(status_code=404, detail="Connection not found")

    try:
        token = await get_valid_access_token(id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to obtain valid token: {str(e)}")

    platform = conn_dict.get("platform")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            if platform == "google":
                res = await client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {token}"}
                )
                if res.status_code != 200:
                    raise HTTPException(status_code=400, detail=f"Google API ping failed: {res.status_code}")
                user_info = res.json()
                return {"success": True, "platform": "google", "message": f"Connected as {user_info.get('email', 'Google Account')}"}

            elif platform == "slack":
                channel_id = body.channel_id if body and body.channel_id else None
                if channel_id:
                    post_res = await client.post(
                        "https://slack.com/api/chat.postMessage",
                        headers={"Authorization": f"Bearer {token}"},
                        json={
                            "channel": channel_id,
                            "text": "Maileo Test Alert: Slack escalation delivery is configured and working."
                        }
                    )
                    post_data = post_res.json()
                    if not post_data.get("ok"):
                        raise HTTPException(status_code=400, detail=f"Slack chat.postMessage failed: {post_data.get('error')}")
                    return {"success": True, "platform": "slack", "channel": channel_id, "ts": post_data.get("ts"), "message": "Test alert delivered to Slack channel."}

                res = await client.get(
                    "https://slack.com/api/auth.test",
                    headers={"Authorization": f"Bearer {token}"}
                )
                data = res.json()
                if not data.get("ok"):
                    raise HTTPException(status_code=400, detail=f"Slack auth.test failed: {data.get('error')}")
                return {"success": True, "platform": "slack", "message": f"Connected to {data.get('team', 'Slack Team')} as @{data.get('user', 'bot')}"}

            elif platform == "jira":
                res = await client.get(
                    "https://api.atlassian.com/oauth/token/accessible-resources",
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}
                )
                if res.status_code != 200:
                    raise HTTPException(status_code=400, detail=f"Jira API ping failed: {res.status_code}")
                sites = res.json()
                return {"success": True, "platform": "jira", "message": f"Connected to {len(sites)} Jira site(s)"}

            else:
                raise HTTPException(status_code=400, detail=f"Unknown platform: {platform}")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Connection test error: {str(e)[:200]}")


# ── 6. PUT /connections/{id}/settings ─────────────────────────────────────

@router.put("/connections/{id}/settings")
async def update_connection_settings(
    id: str,
    body: ConnectionSettingsUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    conn_dict = load_connection(id)
    if not conn_dict:
        raise HTTPException(status_code=404, detail="Connection not found")

    if not authorize_connection_access(current_user, conn_dict, "edit_settings"):
        raise HTTPException(status_code=404, detail="Connection not found")

    new_settings = body.settings
    merged = {**conn_dict.get("settings", {}), **new_settings}

    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor()
        cur.execute("""
            UPDATE platform_connections
            SET settings = %s, updated_at = now()
            WHERE id = %s
        """, (psycopg2.extras.Json(merged), id))
        db_conn.commit()
    finally:
        db_conn.close()

    # If Jira was pending and cloud_id is now chosen, provision workflows
    if conn_dict["platform"] == "jira" and merged.get("cloud_id"):
        conn_dict["settings"] = merged
        try:
            await provision_connection(conn_dict)
        except Exception as e:
            print(f"Warning: Provisioning after jira settings update failed: {e}")

    return {"success": True, "settings": merged}


# ── 7. Direct Metadata Endpoints ──────────────────────────────────────────

@router.get("/connections/{id}/slack/channels")
async def list_slack_channels(
    id: str,
    cursor: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    conn_dict = load_connection(id)
    if not conn_dict or conn_dict["platform"] != "slack":
        raise HTTPException(status_code=404, detail="Connection not found")
    if not authorize_connection_access(current_user, conn_dict, "read_status"):
        raise HTTPException(status_code=404, detail="Connection not found")

    token = await get_valid_access_token(id)
    params = {"types": "public_channel,private_channel", "exclude_archived": "true", "limit": limit}
    if cursor:
        params["cursor"] = cursor

    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(
            "https://slack.com/api/conversations.list",
            params=params,
            headers={"Authorization": f"Bearer {token}"}
        )
    data = res.json()
    if not data.get("ok"):
        raise HTTPException(status_code=400, detail=f"Slack API error: {data.get('error')}")

    channels = [
        {
            "id": c["id"],
            "name": c["name"],
            "is_private": c.get("is_private", False),
            "is_member": c.get("is_member", False),
        }
        for c in data.get("channels", [])
    ]
    next_cursor = data.get("response_metadata", {}).get("next_cursor")
    return {"channels": channels, "next_cursor": next_cursor}


@router.get("/connections/{id}/jira/projects")
async def list_jira_projects(
    id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    conn_dict = load_connection(id)
    if not conn_dict or conn_dict["platform"] != "jira":
        raise HTTPException(status_code=404, detail="Connection not found")
    if not authorize_connection_access(current_user, conn_dict, "read_status"):
        raise HTTPException(status_code=404, detail="Connection not found")

    cloud_id = conn_dict.get("settings", {}).get("cloud_id")
    if not cloud_id:
        raise HTTPException(status_code=400, detail="Jira cloud site not configured")

    token = await get_valid_access_token(id)
    url = f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3/project"
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})

    if res.status_code != 200:
        raise HTTPException(status_code=400, detail=f"Jira API error: {res.status_code}")

    projects = [
        {"id": p["id"], "key": p["key"], "name": p["name"]}
        for p in res.json()
    ]
    return {"projects": projects}


# ── 8. POST /actions/{id}/resolve (Spec 02 §11.6) ─────────────────────────

@router.post("/actions/{id}/resolve")
async def resolve_action_outcome(
    id: str,
    body: ActionResolveRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    user_id = str(current_user.get("user_id") or current_user.get("id"))
    org_id = str(current_user.get("organization_id"))

    db_conn = get_db_connection()
    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM action_requests WHERE id = %s", (id,))
        action = cur.fetchone()

        if not action or str(action["organization_id"]) != org_id or str(action["user_id"]) != user_id:
            raise HTTPException(status_code=404, detail="Action not found")

        if action["status"] != "outcome_unknown":
            raise HTTPException(status_code=400, detail="Only actions in outcome_unknown can be resolved")

        if body.resolution == "mark_succeeded":
            cur.execute("""
                UPDATE action_requests
                SET status = 'succeeded', completed_at = now()
                WHERE id = %s
            """, (id,))
            db_conn.commit()
            return {"status": "succeeded"}

        elif body.resolution == "retry":
            # Creates fresh idempotency key discriminator for manual retry
            cur.execute("""
                UPDATE action_requests
                SET status = 'pending', attempt_count = attempt_count + 1, error_code = NULL, error_detail = NULL
                WHERE id = %s
            """, (id,))
            db_conn.commit()
            return {"status": "pending", "message": "Marked for retry"}

        else:
            raise HTTPException(status_code=400, detail="Invalid resolution. Use 'mark_succeeded' or 'retry'")
    finally:
        db_conn.close()
