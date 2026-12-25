"""
Authentication Routes for Maileo (Spec 01 + Spec 01a)
=====================================================

This module handles:
- Google OAuth login with Spec 01a decision tree:
    1. Active user -> Issue JWT session
    2. Suspended user -> 403 ACCOUNT_SUSPENDED
    3. SUPERADMIN_EMAIL bootstrap -> Transactionally create org + owner + superadmin
    4. Unknown person -> Insert/update signup_requests, issue limited pending token
- GET /api/v1/signup/status (rate-limited, requires pending token)
- GET /api/v1/config/public (returns google_publishing_mode)
- POST /auth/refresh (checks user status in DB, revokes if suspended)
- POST /auth/logout (revokes refresh tokens)
- GET /auth/me (returns current user & org info)
"""

import os
import time
import uuid
import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, HTTPException, Depends, status, Request
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.auth import (
    create_access_token, create_refresh_token, create_pending_token,
    get_current_user, get_pending_user, get_db_connection,
    store_refresh_token, verify_stored_refresh_token, revoke_refresh_token,
    verify_token
)

router = APIRouter(tags=["Authentication"])

DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@127.0.0.1:5432/email_intelligence")

# Simple in-memory rate limiter for GET /api/v1/signup/status
# Maps subject_id -> list of timestamps
_STATUS_RATE_LIMITS: Dict[str, list] = {}
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_REQUESTS = 30


class GoogleAuthRequest(BaseModel):
    """Request model for Google OAuth login."""
    code: str
    redirect_uri: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    """Request model for token refresh."""
    refresh_token: str


def exchange_google_code(code: str, redirect_uri: Optional[str] = None) -> Dict[str, Any]:
    """
    Exchange code with Google for token and user profile info.
    Allows test mocking via MOCK_GOOGLE_AUTH or test hooks.
    """
    client_id = (
        os.getenv("GOOGLE_SIGNIN_CLIENT_ID")
        or os.getenv("GOOGLE_CLIENT_ID")
        or os.getenv("GOOGLE_OAUTH_CLIENT_ID")
        or ""
    )
    client_secret = (
        os.getenv("GOOGLE_SIGNIN_CLIENT_SECRET")
        or os.getenv("GOOGLE_CLIENT_SECRET")
        or os.getenv("GOOGLE_OAUTH_CLIENT_SECRET")
        or ""
    )
    default_redirect = os.getenv("GOOGLE_REDIRECT_URI") or "http://localhost:5173/login"
    actual_redirect = redirect_uri or default_redirect

    if not client_id or not client_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google OAuth client ID and secret not configured."
        )

    token_url = "https://oauth2.googleapis.com/token"
    token_data = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": actual_redirect,
        "grant_type": "authorization_code"
    }

    try:
        token_res = requests.post(token_url, data=token_data, timeout=15)
        token_res.raise_for_status()
        token_json = token_res.json()
        google_access_token = token_json.get("access_token")

        user_info_url = "https://www.googleapis.com/oauth2/v3/userinfo"
        user_info_res = requests.get(
            user_info_url,
            headers={"Authorization": f"Bearer {google_access_token}"},
            timeout=15
        )
        user_info_res.raise_for_status()
        return user_info_res.json()
    except requests.RequestException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Google authentication exchange failed: {str(e)}"
        )


@router.get("/api/v1/config/public")
def get_public_config():
    """Expose public system config to frontend (no secrets)."""
    mode = (os.getenv("GOOGLE_OAUTH_PUBLISHING_MODE") or "production_unverified").strip()
    return {"google_publishing_mode": mode}


@router.post("/auth/google/login")
async def google_login(request: GoogleAuthRequest):
    """
    Sign in with Google following Spec 01a §4:
    1. Verify Google token & extract sub, email, email_verified, name, picture.
    2. Decision tree:
       - User exists -> check status (suspended -> 403, active -> issue tokens)
       - SUPERADMIN_EMAIL bootstrap -> create org + owner + superadmin atomically
       - Unknown person -> record in signup_requests, issue limited pending token
    """
    # Check for test override or live exchange
    mock_sub = os.getenv("_TEST_MOCK_GOOGLE_SUB")
    if mock_sub:
        google_user = {
            "sub": mock_sub,
            "email": (os.getenv("_TEST_MOCK_GOOGLE_EMAIL") or "test@example.com"),
            "email_verified": (os.getenv("_TEST_MOCK_GOOGLE_VERIFIED") or "true").lower() == "true",
            "name": (os.getenv("_TEST_MOCK_GOOGLE_NAME") or "Test User"),
            "picture": os.getenv("_TEST_MOCK_GOOGLE_PICTURE", "")
        }
    else:
        google_user = exchange_google_code(request.code, request.redirect_uri)

    google_sub = google_user.get("sub")
    google_email = (google_user.get("email") or "").strip()
    email_verified = bool(google_user.get("email_verified", False))
    google_name = google_user.get("name") or google_email.split("@")[0]
    google_picture = google_user.get("picture")

    if not google_sub or not google_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Google profile: missing sub or email."
        )

    conn = get_db_connection()
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)

        # ---------------------------------------------------------
        # Path 1: Check if user already exists by google_subject_id
        # ---------------------------------------------------------
        cursor.execute(
            """
            SELECT u.id, u.organization_id, u.email, u.full_name, u.role, u.status, u.is_superadmin,
                   o.name as org_name, o.slug as org_slug, o.plan_tier, o.status as org_status
            FROM users u
            JOIN organizations o ON u.organization_id = o.id
            WHERE u.google_subject_id = %s
            """,
            (google_sub,)
        )
        existing_user = cursor.fetchone()

        if existing_user:
            # Check account suspension (Spec 01a §4.2 case 1a)
            if existing_user["status"] == "suspended":
                cursor.close()
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="ACCOUNT_SUSPENDED"
                )

            # Active user: issue normal session (Spec 01a §4.2 case 1b)
            user_id = str(existing_user["id"])
            org_id = str(existing_user["organization_id"])
            role = existing_user["role"]

            cursor.execute("UPDATE users SET last_login_at = NOW() WHERE id = %s", (existing_user["id"],))
            conn.commit()

            access_token = create_access_token({
                "user_id": user_id,
                "organization_id": org_id,
                "role": role,
                "email": existing_user["email"],
                "is_superadmin": bool(existing_user.get("is_superadmin", False))
            })
            refresh_tok = create_refresh_token(user_id)
            store_refresh_token(user_id, refresh_tok)

            cursor.close()
            conn.close()
            return {
                "status": "authenticated",
                "access_token": access_token,
                "refresh_token": refresh_tok,
                "user": {
                    "id": user_id,
                    "email": existing_user["email"],
                    "full_name": existing_user["full_name"],
                    "role": role,
                    "is_superadmin": bool(existing_user.get("is_superadmin", False))
                },
                "organization": {
                    "id": org_id,
                    "name": existing_user["org_name"],
                    "slug": existing_user["org_slug"],
                    "plan_tier": existing_user["plan_tier"],
                    "status": existing_user["org_status"]
                }
            }

        # ---------------------------------------------------------
        # Path 2: BOOTSTRAP Superadmin (Spec 01a §4.2 case 2)
        # ---------------------------------------------------------
        superadmin_email = os.getenv("SUPERADMIN_EMAIL", "").strip().lower()
        if superadmin_email and google_email.lower() == superadmin_email and email_verified:
            # Transactionally create organization, superadmin user, and link created_by_user_id
            try:
                org_name = f"{google_name}'s workspace"
                base_slug = f"superadmin-org-{uuid.uuid4().hex[:6]}"
                cursor.execute(
                    """
                    INSERT INTO organizations (name, slug, plan_tier, status)
                    VALUES (%s, %s, 'standard', 'active')
                    RETURNING id
                    """,
                    (org_name, base_slug)
                )
                org_row = cursor.fetchone()
                new_org_id = org_row["id"]

                cursor.execute(
                    """
                    INSERT INTO users (organization_id, email, full_name, google_subject_id, role, status, is_superadmin, last_login_at)
                    VALUES (%s, %s, %s, %s, 'owner', 'active', TRUE, NOW())
                    RETURNING id
                    """,
                    (new_org_id, google_email, google_name, google_sub)
                )
                user_row = cursor.fetchone()
                new_user_id = user_row["id"]

                # Link organization creator
                cursor.execute(
                    "UPDATE organizations SET created_by_user_id = %s WHERE id = %s",
                    (new_user_id, new_org_id)
                )

                # Seed user profile if needed
                cursor.execute(
                    """
                    INSERT INTO user_profiles (name, tone_preference, signature, daily_goal, organization_id, user_id)
                    VALUES (%s, 'Professional', %s, 'Manage intelligence hub.', %s, %s)
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    (google_name, f"Best regards,\n{google_name}", new_org_id, new_user_id)
                )

                # Mark any existing signup request approved
                cursor.execute(
                    """
                    UPDATE signup_requests
                    SET status = 'approved', decided_at = NOW(), decided_by_user_id = %s,
                        created_user_id = %s, created_organization_id = %s, decision_note = 'Superadmin Bootstrap'
                    WHERE google_subject_id = %s
                    """,
                    (new_user_id, new_user_id, new_org_id, google_sub)
                )

                conn.commit()
            except Exception as e:
                conn.rollback()
                cursor.close()
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Bootstrap superadmin failed: {e}"
                )

            user_id_str = str(new_user_id)
            org_id_str = str(new_org_id)

            access_token = create_access_token({
                "user_id": user_id_str,
                "organization_id": org_id_str,
                "role": "owner",
                "email": google_email,
                "is_superadmin": True
            })
            refresh_tok = create_refresh_token(user_id_str)
            store_refresh_token(user_id_str, refresh_tok)

            cursor.close()
            conn.close()
            return {
                "status": "authenticated",
                "access_token": access_token,
                "refresh_token": refresh_tok,
                "user": {
                    "id": user_id_str,
                    "email": google_email,
                    "full_name": google_name,
                    "role": "owner",
                    "is_superadmin": True
                },
                "organization": {
                    "id": org_id_str,
                    "name": org_name,
                    "slug": base_slug,
                    "plan_tier": "standard",
                    "status": "active"
                }
            }

        # ---------------------------------------------------------
        # Path 3: Unknown Person (Self-Serve Request + Approval Flow)
        # ---------------------------------------------------------
        cursor.execute(
            """
            SELECT id, status, decision_note
            FROM signup_requests
            WHERE google_subject_id = %s
            """,
            (google_sub,)
        )
        req_row = cursor.fetchone()

        if not req_row:
            # First time visitor: Create pending request
            cursor.execute(
                """
                INSERT INTO signup_requests (google_subject_id, email, full_name, picture_url, status, requested_at, last_login_attempt_at)
                VALUES (%s, %s, %s, %s, 'pending', NOW(), NOW())
                """,
                (google_sub, google_email, google_name, google_picture)
            )
            conn.commit()
            current_status = "pending"
            decision_note = None
        else:
            current_status = req_row["status"]
            decision_note = req_row["decision_note"]

            if current_status == "pending":
                cursor.execute(
                    "UPDATE signup_requests SET last_login_attempt_at = NOW() WHERE google_subject_id = %s",
                    (google_sub,)
                )
                conn.commit()
            elif current_status == "approved":
                # Inconsistent state: request is approved but no user was found in path 1
                cursor.close()
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Inconsistent state: signup request is approved but user record does not exist."
                )

        cursor.close()
        conn.close()

        # Issue limited token (authorizes ONLY GET /api/v1/signup/status)
        pending_token = create_pending_token({
            "google_subject_id": google_sub,
            "email": google_email
        })

        if current_status == "rejected":
            return {
                "status": "rejected",
                "decision_note": decision_note,
                "pending_token": pending_token
            }

        return {
            "status": "pending_approval",
            "decision_note": decision_note,
            "pending_token": pending_token
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"[Auth] Login error: {e}")
        if 'conn' in locals() and conn:
            conn.close()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal login error"
        )


@router.get("/api/v1/signup/status")
@router.get("/auth/signup/status")
def check_signup_status(pending_user: Dict[str, Any] = Depends(get_pending_user)):
    """
    Check the status of a pending signup request.
    Authorizes ONLY via token with scope='signup_status'.
    Rate-limited per subject_id (Spec 01a §7).
    """
    sub = pending_user.get("sub")
    if not sub:
        raise HTTPException(status_code=400, detail="Invalid token subject")

    # Simple rate limiting per token
    now = time.time()
    history = _STATUS_RATE_LIMITS.get(sub, [])
    # Filter timestamps in window
    history = [t for t in history if now - t < RATE_LIMIT_WINDOW_SECONDS]
    if len(history) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded on status check. Please wait."
        )
    history.append(now)
    _STATUS_RATE_LIMITS[sub] = history

    conn = get_db_connection()
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            """
            SELECT status, decision_note, requested_at, decided_at
            FROM signup_requests
            WHERE google_subject_id = %s
            """,
            (sub,)
        )
        row = cursor.fetchone()
        cursor.close()
        conn.close()

        if not row:
            return {"status": "not_found", "decision_note": None}

        return {
            "status": row["status"],
            "decision_note": row["decision_note"]
        }
    except Exception as e:
        print(f"[Auth] Signup status error: {e}")
        raise HTTPException(status_code=500, detail="Database error retrieving status")


@router.post("/auth/refresh")
async def refresh_token(request: RefreshTokenRequest):
    """
    Refresh an access token using a refresh token.
    Checks DB user status (suspension causes revocation and 403).
    """
    payload = verify_token(request.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )

    user_id = payload.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token payload"
        )

    # Check database storage
    if not verify_stored_refresh_token(user_id, request.refresh_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token revoked or expired"
        )

    # Check database user status
    try:
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            """
            SELECT id, organization_id, role, email, status, is_superadmin
            FROM users
            WHERE id = %s
            """,
            (user_id,)
        )
        user_row = cursor.fetchone()
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Database error during token refresh: {e}")
        raise HTTPException(status_code=500, detail="Database error during refresh")

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found")

    # If suspended, revoke refresh tokens and block (Spec 01a §7)
    if user_row.get("status") == "suspended":
        revoke_refresh_token(user_id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ACCOUNT_SUSPENDED"
        )

    new_access_token = create_access_token({
        "user_id": str(user_row["id"]),
        "organization_id": str(user_row["organization_id"]),
        "role": user_row["role"],
        "email": user_row["email"],
        "is_superadmin": bool(user_row.get("is_superadmin", False))
    })

    new_refresh_token = create_refresh_token(user_id)
    store_refresh_token(user_id, new_refresh_token)

    return {
        "access_token": new_access_token,
        "refresh_token": new_refresh_token
    }


@router.post("/auth/logout")
async def logout(current_user: dict = Depends(get_current_user)):
    """Revoke all refresh tokens for current user."""
    user_id = current_user.get("user_id")
    if user_id:
        revoke_refresh_token(user_id)
    return {"status": "success", "message": "Logged out successfully"}


@router.get("/auth/me")
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    """Return the verified current user and organization."""
    return {
        "id": current_user["user_id"],
        "email": current_user["email"],
        "full_name": current_user.get("full_name"),
        "role": current_user["role"],
        "is_superadmin": current_user.get("is_superadmin", False),
        "status": current_user.get("status", "active"),
        "organization": {
            "id": current_user["organization_id"],
            "name": current_user.get("org_name"),
            "slug": current_user.get("org_slug"),
            "status": current_user.get("org_status")
        }
    }


@router.post("/auth/dev-session")
async def create_dev_session():
    """
    Development-only auto-login for the configured demo account.
    Strictly disabled unless APP_ENV=development and AUTO_LOGIN_DEMO_USER=true.
    """
    app_env = (os.getenv("APP_ENV") or "").strip().lower()
    auto_login = (os.getenv("AUTO_LOGIN_DEMO_USER") or "").strip().lower()
    if app_env != "development" or auto_login != "true":
        raise HTTPException(status_code=404, detail="Not found")

    demo_email = (os.getenv("DEMO_GMAIL_ADDRESS") or "tcjexample@gmail.com").strip().lower()
    conn = get_db_connection()
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            """
            SELECT u.id, u.email, u.full_name, u.organization_id, u.role, u.status, u.is_superadmin,
                   o.name AS org_name, o.slug AS org_slug, o.status AS org_status
            FROM users u
            JOIN organizations o ON o.id = u.organization_id
            WHERE LOWER(u.email) = %s AND u.status = 'active'
            LIMIT 1
            """,
            (demo_email,)
        )
        user_row = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    if not user_row:
        raise HTTPException(status_code=404, detail="Demo user not found")

    user_id = str(user_row["id"])
    org_id = str(user_row["organization_id"])
    access_token = create_access_token({
        "user_id": user_id,
        "organization_id": org_id,
        "role": user_row["role"],
        "email": user_row["email"],
        "is_superadmin": bool(user_row.get("is_superadmin", False))
    })
    refresh_token = create_refresh_token(user_id)
    store_refresh_token(user_id, refresh_token)

    return {
        "status": "authenticated",
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user": {
            "id": user_id,
            "email": user_row["email"],
            "full_name": user_row.get("full_name"),
            "role": user_row["role"],
            "is_superadmin": bool(user_row.get("is_superadmin", False)),
            "organization": {
                "id": org_id,
                "name": user_row.get("org_name"),
                "slug": user_row.get("org_slug"),
                "status": user_row.get("org_status"),
            },
        },
    }
