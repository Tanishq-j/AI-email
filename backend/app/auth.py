"""
Authentication Module for Maileo
==================================

This module handles JWT token generation, validation, and middleware
for multi-tenant authentication with Google OAuth sign-in and Spec 01a amendments:
- Self-serve signup requests & superadmin approval
- User status checking (active / suspended) verified against DB on every request
- Limited scope ("signup_status") tokens for pending requesters
- Superadmin enforcement verified against DB on every request
"""

import os
import jwt
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import psycopg2
from psycopg2.extras import RealDictCursor
import hashlib
from app.database import get_db_connection, get_system_connection, set_current_tenant_org

# Configuration
SECRET_KEY = (os.getenv("JWT_SECRET_KEY") or "your-secret-key-change-in-production")
if (os.getenv("APP_ENV") or "").strip().lower() == "production":
    _jwt_secret = os.getenv("JWT_SECRET_KEY") or ""
    if len(_jwt_secret) < 32 or _jwt_secret == "your-secret-key-change-in-production":
        raise RuntimeError("JWT_SECRET_KEY must be set to at least 32 characters in production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 30
PENDING_TOKEN_EXPIRE_HOURS = 24

DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@127.0.0.1:5432/email_intelligence")

security = HTTPBearer(auto_error=False)


def create_access_token(data: Dict[str, Any]) -> str:
    """
    Create a short-lived JWT access token (~15 min).
    Payload includes user_id, organization_id, role, email, is_superadmin (UI hint only).
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "access",
        "scope": "access"
    })
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_pending_token(data: Dict[str, Any]) -> str:
    """
    Create a limited-scope 24-hour token for users awaiting signup approval.
    Carries scope='signup_status', NO organization_id, NO user_id.
    Authorizes ONLY GET /api/v1/signup/status.
    """
    to_encode = {
        "sub": str(data.get("google_subject_id", "")),
        "email": str(data.get("email", "")),
        "exp": datetime.utcnow() + timedelta(hours=PENDING_TOKEN_EXPIRE_HOURS),
        "iat": datetime.utcnow(),
        "type": "pending",
        "scope": "signup_status"
    }
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    """Create a long-lived refresh token."""
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "user_id": str(user_id),
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "refresh"
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def hash_refresh_token(token: str) -> str:
    """Hash a refresh token for secure storage in database."""
    return hashlib.sha256(token.encode()).hexdigest()


def verify_token(token: str) -> Dict[str, Any]:
    """
    Verify and decode a JWT token.
    Raises HTTPException if invalid or expired.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Dict[str, Any]:
    """
    FastAPI dependency to authenticate requests for all standard protected endpoints.
    
    Security requirements (Spec 01a §4.3 & §4.4):
    1. Reject tokens with scope != 'access' (e.g. pending 'signup_status' tokens).
    2. Load user's status directly from the database on every request.
    3. If status == 'suspended', respond HTTP 403 ACCOUNT_SUSPENDED.
    4. Populate is_superadmin strictly from the DB row.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = verify_token(token)

    # Reject pending limited tokens on normal endpoints
    token_scope = payload.get("scope", "access")
    if token_scope != "access" or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Limited token cannot access this endpoint. Signup status only."
        )

    user_id = payload.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user_id"
        )

    # Database verification on every request (Spec 01a §4.4)
    try:
        conn = get_system_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(
            """
            SELECT u.id, u.organization_id, u.email, u.full_name, u.role, u.status, u.is_superadmin,
                   o.name as org_name, o.slug as org_slug, o.status as org_status
            FROM users u
            JOIN organizations o ON u.organization_id = o.id
            WHERE u.id = %s
            """,
            (user_id,)
        )
        user_row = cursor.fetchone()
        cursor.close()
        conn.close()
        if user_row and user_row.get("organization_id"):
            set_current_tenant_org(str(user_row["organization_id"]))
    except Exception as e:
        print(f"[Auth] DB error verifying user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error verifying user authorization"
        )

    if not user_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer exists"
        )

    # Check suspension status
    if user_row.get("status") == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ACCOUNT_SUSPENDED"
        )

    return {
        "id": str(user_row["id"]),
        "user_id": str(user_row["id"]),
        "organization_id": str(user_row["organization_id"]),
        "role": user_row["role"],
        "email": user_row["email"],
        "full_name": user_row.get("full_name"),
        "status": user_row.get("status", "active"),
        "is_superadmin": bool(user_row.get("is_superadmin", False)),
        "org_name": user_row.get("org_name"),
        "org_slug": user_row.get("org_slug"),
        "org_status": user_row.get("org_status")
    }


def require_superadmin(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """
    FastAPI dependency requiring is_superadmin = TRUE verified from database (Spec 01a §4.4).
    Non-superadmin callers receive HTTP 403.
    """
    if not current_user.get("is_superadmin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superadmin access required"
        )
    return current_user


def get_organization_id(current_user: Dict[str, Any] = Depends(get_current_user)) -> str:
    """Convenience dependency to get organization_id from authenticated user."""
    return current_user["organization_id"]


def get_pending_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Dict[str, Any]:
    """
    FastAPI dependency to authenticate the limited GET /api/v1/signup/status endpoint.
    Requires token with scope='signup_status'.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = verify_token(token)

    if payload.get("scope") != "signup_status":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid scope for signup status check"
        )

    return payload


def validate_refresh_token(refresh_token: str) -> Optional[Dict[str, Any]]:
    """Verify a refresh token and return payload if valid."""
    try:
        payload = jwt.decode(refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "refresh":
            return None
        return payload
    except jwt.PyJWTError:
        return None


def store_refresh_token(user_id: str, refresh_token: str) -> bool:
    """Store a hashed refresh token in the database for the user."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM refresh_tokens WHERE user_id = %s", (user_id,))
        hashed_token = hash_refresh_token(refresh_token)
        cursor.execute(
            """
            INSERT INTO refresh_tokens (user_id, token_hash, expires_at)
            VALUES (%s, %s, %s)
            """,
            (user_id, hashed_token, datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS))
        )
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error storing refresh token: {e}")
        return False


def verify_stored_refresh_token(user_id: str, refresh_token: str) -> bool:
    """Verify that a refresh token exists and is valid in the database."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        hashed_token = hash_refresh_token(refresh_token)
        cursor.execute(
            """
            SELECT COUNT(*) FROM refresh_tokens
            WHERE user_id = %s AND token_hash = %s AND expires_at > NOW()
            """,
            (user_id, hashed_token)
        )
        count = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        return count > 0
    except Exception as e:
        print(f"Error verifying refresh token: {e}")
        return False


def revoke_refresh_token(user_id: str) -> bool:
    """Revoke all refresh tokens for a user."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM refresh_tokens WHERE user_id = %s", (user_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error revoking refresh token: {e}")
        return False


def ensure_refresh_tokens_table():
    """Ensure refresh_tokens table exists."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                id SERIAL PRIMARY KEY,
                user_id UUID NOT NULL REFERENCES users(id),
                token_hash TEXT NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, token_hash)
            );
            CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens (user_id);
        """)
        conn.commit()
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error ensuring refresh_tokens table: {e}")


# Initialize table on import
ensure_refresh_tokens_table()
