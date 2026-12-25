#!/usr/bin/env python3
"""
Maileo Deployment Preflight Check (Spec 06 §4.8)
================================================

Validates all production configurations, security boundaries, database roles,
and service dependencies before launching containers or executing migrations.
Fails fast with exit code 1 and actionable errors.
"""

import os
import sys
import re
import urllib.parse
from typing import List, Tuple

def check_env_vars() -> List[str]:
    errors = []
    app_env = os.getenv("APP_ENV", "development").lower()

    # Core URLs
    domain = os.getenv("DOMAIN")
    if not domain and app_env == "production":
        errors.append("DOMAIN environment variable must be set in production")

    app_base_url = os.getenv("APP_BASE_URL", "")
    api_base_url = os.getenv("API_BASE_URL", "")
    if app_env == "production":
        if not app_base_url.startswith("https://"):
            errors.append(f"APP_BASE_URL must begin with https:// in production: {app_base_url}")
        if not api_base_url.startswith("https://"):
            errors.append(f"API_BASE_URL must begin with https:// in production: {api_base_url}")

    # Testing Fallback Prohibitions
    if app_env == "production":
        if os.getenv("ALLOW_FAKE_REDIS", "false").lower() in ("true", "1"):
            errors.append("ALLOW_FAKE_REDIS cannot be enabled in production")
        if os.getenv("ALLOW_INPROCESS_LOCK_FALLBACK", "false").lower() in ("true", "1"):
            errors.append("ALLOW_INPROCESS_LOCK_FALLBACK cannot be enabled in production")

    # JWT Secret
    jwt_secret = os.getenv("JWT_SECRET_KEY", "")
    if len(jwt_secret) < 32:
        errors.append("JWT_SECRET_KEY must be at least 32 characters long")

    # Fernet Keys
    raw_keys = os.getenv("TOKEN_ENCRYPTION_KEYS", "")
    if not raw_keys:
        errors.append("TOKEN_ENCRYPTION_KEYS is required")
    else:
        from cryptography.fernet import Fernet
        for key in raw_keys.split(","):
            key = key.strip()
            try:
                Fernet(key.encode("utf-8"))
            except Exception as e:
                errors.append(f"Invalid Fernet key in TOKEN_ENCRYPTION_KEYS: {e}")

    # Google Publishing Mode
    pub_mode = os.getenv("GOOGLE_OAUTH_PUBLISHING_MODE", "testing").lower()
    if pub_mode not in ("testing", "production_unverified", "production_verified"):
        errors.append(f"Invalid GOOGLE_OAUTH_PUBLISHING_MODE: '{pub_mode}'. Must be testing, production_unverified, or production_verified")

    # OAuth Redirect URI Matching
    google_redirect = os.getenv("GOOGLE_OAUTH_REDIRECT_URI", "")
    if google_redirect and api_base_url and not google_redirect.startswith(api_base_url):
        errors.append(f"GOOGLE_OAUTH_REDIRECT_URI ({google_redirect}) does not match API_BASE_URL ({api_base_url})")

    slack_redirect = os.getenv("SLACK_REDIRECT_URI", "")
    if slack_redirect and api_base_url and not slack_redirect.startswith(api_base_url):
        errors.append(f"SLACK_REDIRECT_URI ({slack_redirect}) does not match API_BASE_URL ({api_base_url})")

    atlassian_redirect = os.getenv("ATLASSIAN_REDIRECT_URI", "")
    if atlassian_redirect and api_base_url and not atlassian_redirect.startswith(api_base_url):
        errors.append(f"ATLASSIAN_REDIRECT_URI ({atlassian_redirect}) does not match API_BASE_URL ({api_base_url})")

    return errors


def check_database() -> List[str]:
    errors = []
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        return ["DATABASE_URL is not configured"]

    try:
        import psycopg2
        conn = psycopg2.connect(db_url, connect_timeout=5)
        cur = conn.cursor()

        # Check current user is maileo_app in production
        app_env = os.getenv("APP_ENV", "development").lower()
        cur.execute("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;")
        row = cur.fetchone()
        if row:
            current_user, rolsuper, rolbypass = row
            if app_env == "production":
                if current_user != "maileo_app":
                    errors.append(f"DATABASE_URL user must be 'maileo_app', found: '{current_user}'")
                if rolsuper:
                    errors.append("Application database user has SUPERUSER privileges; prohibited by Spec 05 §2")
                if rolbypass:
                    errors.append("Application database user has BYPASSRLS privileges; prohibited by Spec 05 §2")

        cur.close()
        conn.close()
    except Exception as e:
        errors.append(f"Database connection check failed: {e}")

    return errors


def check_redis() -> List[str]:
    errors = []
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        return ["REDIS_URL is not configured"]

    try:
        import redis
        client = redis.from_url(redis_url, socket_timeout=3)
        res = client.ping()
        if not res:
            errors.append("Redis ping did not return True")
    except Exception as e:
        errors.append(f"Redis connection check failed: {e}")

    return errors


def main() -> int:
    print("=" * 60)
    print("Maileo Production Preflight Verification")
    print("=" * 60)

    env_errors = check_env_vars()
    db_errors = check_database()
    redis_errors = check_redis()

    all_errors = env_errors + db_errors + redis_errors

    if all_errors:
        print("\nPREFLIGHT CHECKS FAILED:")
        for idx, err in enumerate(all_errors, 1):
            print(f"  [{idx}] {err}")
        print("\nResolve all configuration errors before starting Maileo.")
        return 1

    print("\nAll preflight checks PASSED successfully.")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
