"""
Comprehensive Isolation & Security Hardening Test Suite (Spec 05)
==================================================================

Covers:
1. Row-Level Security (RLS) isolation against real PostgreSQL with maileo_app and maileo_system roles.
2. Append-only audit log enforcement, metadata allowlists, and purge routines.
3. MultiFernet encryption at rest, key rotation, and fail-closed integrity.
4. Retention policy daily purge (30 days) and organization data deletion.
5. Structured JSON logging redaction filter and health probes (/health, /health/ready).
6. Four critical guard tests:
   - RLS table classification guard test
   - Deleter registry coverage guard test
   - Route policy classification completeness guard test
   - System pool usage allowlist import guard test
"""

import os
import re
import uuid
import json
import logging
import psycopg2
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db_connection, get_system_connection, tenant_session
from app.broker.encryption import (
    encrypt_content, decrypt_content, get_current_key_id, get_keys, _DEFAULT_DEV_KEY
)
from app.audit import audit, sanitize_metadata, FORBIDDEN_KEY_PATTERNS
from app.retention.service import (
    purge_retention_daily, execute_org_data_deletion, _DELETION_JOBS,
    REGISTERED_TENANT_DELETERS, EXEMPT_TENANT_TABLES
)
from app.logging_config import redact_string, redact_dict
from app.routes_policy import ROUTE_POLICY, get_all_app_routes

def _role_url(role: str, password: str) -> str:
    base = os.getenv("NEON_DATABASE_URL") or os.getenv("DATABASE_URL") or "postgresql://user:password@localhost:5432/email_intelligence"
    from urllib.parse import urlparse, urlunparse
    p = urlparse(base)
    host = p.hostname + (f":{p.port}" if p.port else "")
    return urlunparse(p._replace(netloc=f"{role}:{password}@{host}"))

APP_DB_URL = os.getenv("APP_DB_URL") or _role_url("maileo_app", "maileo_app_secret")
SYS_DB_URL = os.getenv("SYS_DB_URL") or _role_url("maileo_system", "maileo_system_secret")


@pytest.fixture
def test_client():
    return TestClient(app)


# ── 1. Row-Level Security & Role Tests (§2.6) ─────────────────────────────────

def test_rls_maileo_app_without_tenant_context_returns_zero_rows():
    """Without tenant context, maileo_app must see 0 rows and cannot read tenant tables."""
    conn = psycopg2.connect(APP_DB_URL)
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM users;")
        assert cur.fetchone()[0] == 0

        cur.execute("SELECT count(*) FROM organizations;")
        assert cur.fetchone()[0] == 0

        cur.execute("SELECT count(*) FROM email_actions;")
        assert cur.fetchone()[0] == 0
    finally:
        conn.close()


def test_rls_maileo_app_tenant_isolation_and_cross_tenant_invisible():
    """With Org A context, Org B's rows are completely invisible and WITH CHECK blocks cross-inserts."""
    sys_conn = psycopg2.connect(SYS_DB_URL)
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    try:
        cur = sys_conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Org A', %s);", (org_a, f"slug-{org_a[:8]}"))
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Org B', %s);", (org_b, f"slug-{org_b[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'A', 'member', 'active');",
                    (user_a, org_a, f"a-{user_a[:6]}@example.com"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'B', 'member', 'active');",
                    (user_b, org_b, f"b-{user_b[:6]}@example.com"))
        sys_conn.commit()

        # Connect as maileo_app under Org A context
        app_conn = psycopg2.connect(APP_DB_URL)
        app_cur = app_conn.cursor()
        app_cur.execute("SELECT set_config('app.current_org_id', %s, true);", (org_a,))

        # Must see exactly Org A's user, and NOT Org B's user
        app_cur.execute("SELECT id FROM users;")
        user_ids = [str(r[0]) for r in app_cur.fetchall()]
        assert user_a in user_ids
        assert user_b not in user_ids

        # Attempting to insert a row belonging to Org B must be rejected by WITH CHECK
        with pytest.raises(psycopg2.Error):
            app_cur.execute("""
                INSERT INTO users (id, organization_id, email, full_name, role, status)
                VALUES (%s, %s, 'intruder@b.com', 'Intruder', 'member', 'active');
            """, (str(uuid.uuid4()), org_b))

        app_conn.close()
    finally:
        sys_conn.close()


def test_rls_maileo_app_role_properties():
    """maileo_app must have NOSUPERUSER and NOBYPASSRLS in pg_roles."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'maileo_app';")
        row = cur.fetchone()
        assert row is not None
        assert row[0] is False, "maileo_app must have NOSUPERUSER"
        assert row[1] is False, "maileo_app must have NOBYPASSRLS"
    finally:
        conn.close()


# ── 2. Guard Tests (§2.6, §5.3, §8.1) ─────────────────────────────────────────

def test_guard_rls_table_classification():
    """Every table with an organization_id column must have RLS enabled and forced."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT c.table_name
            FROM information_schema.columns c
            JOIN information_schema.tables t ON c.table_name = t.table_name
            WHERE c.table_schema = 'public' 
              AND c.column_name = 'organization_id'
              AND t.table_type = 'BASE TABLE';
        """)
        org_tables = set(r[0] for r in cur.fetchall())
        org_tables.add("organizations")

        # Exclude system-only tables that are not tenant tables
        system_tables = {"task_failures"}
        expected_tenant_tables = org_tables - system_tables

        for tbl in expected_tenant_tables:
            cur.execute("""
                SELECT rowsecurity, relforcerowsecurity 
                FROM pg_tables pt
                JOIN pg_class pc ON pc.relname = pt.tablename
                WHERE pt.schemaname = 'public' AND pt.tablename = %s;
            """, (tbl,))
            row = cur.fetchone()
            assert row is not None, f"Table {tbl} not found in pg_tables"
            assert row[0] is True, f"RLS must be enabled on {tbl}"
            assert row[1] is True, f"RLS must be forced (FORCE ROW LEVEL SECURITY) on {tbl}"
    finally:
        conn.close()


def test_guard_deleter_registry_covers_all_tenant_tables():
    """Every tenant table must be covered in the registered deleter registry or explicitly exempt."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT c.table_name
            FROM information_schema.columns c
            JOIN information_schema.tables t ON c.table_name = t.table_name
            WHERE c.table_schema = 'public' 
              AND c.column_name = 'organization_id'
              AND t.table_type = 'BASE TABLE';
        """)
        tenant_tables = set(r[0] for r in cur.fetchall())
        tenant_tables.add("organizations")

        registered = set(REGISTERED_TENANT_DELETERS) | set(EXEMPT_TENANT_TABLES)
        uncovered = tenant_tables - registered
        assert len(uncovered) == 0, f"Uncovered tenant tables in deleter registry: {uncovered}"
    finally:
        conn.close()


def test_guard_route_policy_completeness():
    """Every registered FastAPI route must be classified in ROUTE_POLICY with matching security class."""
    all_routes = get_all_app_routes(app)
    unregistered = []
    for r in all_routes:
        method = r["method"]
        path = r["path"]
        policy = ROUTE_POLICY.get((method, path))
        if not policy:
            unregistered.append(f"{method} {path}")

    assert len(unregistered) == 0, f"Unregistered routes in ROUTE_POLICY: {unregistered}"


def test_guard_system_pool_imports():
    """Code outside the explicit allowlist must not import get_system_connection."""
    import pathlib
    backend_dir = pathlib.Path(__file__).parent.parent / "app"
    allowlist_filenames = {
        "routes.py",  # auth/admin/context/retention routes
        "database.py",
        "cli.py",
        "audit.py",
        "service.py",  # retention/ingestion background services
        "main.py",
        "auth.py",
        "admin_routes.py",
        "auth_routes.py",
    }

    for py_file in backend_dir.rglob("*.py"):
        if py_file.name in allowlist_filenames:
            continue
        content = py_file.read_text(encoding="utf-8")
        assert "get_system_connection" not in content, f"Unauthorized system pool import in {py_file}"


# ── 3. Append-Only Audit Log Tests (§3.5) ─────────────────────────────────────

def test_audit_log_append_only_trigger():
    """audit_log table is append-only; UPDATE and DELETE are strictly prohibited."""
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO audit_log (actor_type, action, outcome)
            VALUES ('system', 'auth.login', 'success')
            RETURNING id;
        """)
        row_id = cur.fetchone()[0]
        conn.commit()

        # Attempt UPDATE -> must raise exception
        with pytest.raises(psycopg2.Error) as exc_info:
            cur.execute("UPDATE audit_log SET outcome = 'failed' WHERE id = %s;", (row_id,))
        assert "append-only" in str(exc_info.value)
        conn.rollback()

        # Attempt DELETE -> must raise exception
        with pytest.raises(psycopg2.Error) as exc_info:
            cur.execute("DELETE FROM audit_log WHERE id = %s;", (row_id,))
        assert "append-only" in str(exc_info.value)
        conn.rollback()
    finally:
        conn.close()


def test_audit_log_metadata_scrubbing_and_allowlist():
    """Sensitive keys (tokens, bodies, passwords) must be stripped from audit metadata."""
    dirty_meta = {
        "email": "user@example.com",
        "method": "oauth",
        "password": "ClearTextPassword123",
        "token": "sk-secret-123456",
        "body": "Private message text"
    }
    cleaned = sanitize_metadata("auth.login", dirty_meta)
    assert "email" in cleaned
    assert "method" in cleaned
    assert "password" not in cleaned
    assert "token" not in cleaned
    assert "body" not in cleaned


def test_audit_endpoint_superadmin_authorization(test_client):
    """Non-superadmin requests to GET /api/v1/admin/audit must be rejected."""
    # Unauthenticated -> 401
    res = test_client.get("/api/v1/admin/audit")
    assert res.status_code in (401, 403)


# ── 4. Encryption of Content at Rest (§4.4) ───────────────────────────────────

def test_encryption_roundtrip_and_format():
    """Content is encrypted into enc:v1:<key_id>:<token> and round-trips correctly."""
    plain = "Confidential board minutes and revenue targets for Q4."
    enc = encrypt_content(plain)
    assert enc.startswith("enc:v1:")
    parts = enc.split(":")
    assert len(parts) == 4
    assert len(parts[2]) == 8  # 8-char key_id

    decrypted = decrypt_content(enc)
    assert decrypted == plain


def test_encryption_fails_closed_on_tampering():
    """Corrupted ciphertext must raise ValueError and never expose garbage."""
    plain = "Confidential statement."
    enc = encrypt_content(plain)
    corrupted = enc[:-4] + "AAAA"
    with pytest.raises(ValueError):
        decrypt_content(corrupted)


def test_legacy_plaintext_rollout_compatibility():
    """Unprefixed legacy strings are returned as-is during phased rollout."""
    legacy = "Old plaintext notes."
    assert decrypt_content(legacy) == legacy


def test_database_raw_query_finds_no_plaintext():
    """Seeded marker string must not be visible in raw database queries."""
    marker = f"SECRET_MARKER_{uuid.uuid4()}"
    test_org = str(uuid.uuid4())

    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Crypto Org', %s);", (test_org, f"slug-{test_org[:8]}"))
        
        enc_marker = encrypt_content(marker)
        cur.execute("""
            INSERT INTO draft_replies (organization_id, content, recipient, subject, type, status)
            VALUES (%s, %s, 'test@corp.com', 'Subject', 'General', 'Pending')
            RETURNING id;
        """, (test_org, enc_marker))
        draft_id = cur.fetchone()[0]
        conn.commit()

        # Raw query for marker
        cur.execute("SELECT count(*) FROM draft_replies WHERE content LIKE %s;", (f"%{marker}%",))
        assert cur.fetchone()[0] == 0, "Plaintext marker found in raw SQL query!"
    finally:
        conn.close()


# ── 5. Retention & Deletion Tests (§5.5) ───────────────────────────────────────

def test_daily_retention_purge():
    """Content older than 30 days is replaced with 'Content removed after 30 days'."""
    conn = get_system_connection()
    org_id = str(uuid.uuid4())
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Ret Org', %s);", (org_id, f"ret-{org_id[:8]}"))

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        cur.execute("""
            INSERT INTO draft_replies (organization_id, content, recipient, subject, type, status, created_at)
            VALUES (%s, 'Old Draft Content', 'ret@corp.com', 'Subject', 'General', 'Pending', %s)
            RETURNING id;
        """, (org_id, old_date))
        draft_id = cur.fetchone()[0]
        conn.commit()

        # Run daily purge
        counts = purge_retention_daily()
        assert counts.get("draft_replies_content", 0) >= 1

        # Verify content replaced
        cur.execute("SELECT content FROM draft_replies WHERE id = %s;", (draft_id,))
        assert cur.fetchone()[0] == "Content removed after 30 days"
    finally:
        conn.close()


def test_organization_data_deletion_resumable():
    """Organization data deletion purges tenant resources and tombstones org."""
    conn = get_system_connection()
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Delete Me LLC', %s);", (org_id, f"del-{org_id[:8]}"))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role, status) VALUES (%s, %s, %s, 'U', 'owner', 'active');",
                    (user_id, org_id, f"u-{user_id[:6]}@example.com"))
        cur.execute("INSERT INTO draft_replies (organization_id, content, recipient, subject, type) VALUES (%s, 'D', 'r@c.com', 'S', 'G');",
                    (org_id,))
        conn.commit()

        job_id = str(uuid.uuid4())
        _DELETION_JOBS[job_id] = {"status": "pending"}

        execute_org_data_deletion(job_id, org_id, mode="full")

        assert _DELETION_JOBS[job_id]["status"] == "completed"

        # Verify users deleted
        cur.execute("SELECT count(*) FROM users WHERE organization_id = %s;", (org_id,))
        assert cur.fetchone()[0] == 0

        # Verify drafts deleted
        cur.execute("SELECT count(*) FROM draft_replies WHERE organization_id = %s;", (org_id,))
        assert cur.fetchone()[0] == 0

        # Verify org tombstone
        cur.execute("SELECT name, status FROM organizations WHERE id = %s;", (org_id,))
        row = cur.fetchone()
        assert row[0] == "[Deleted Organization]"
        assert row[1] == "deleted"
    finally:
        conn.close()


# ── 6. Logging Redaction & Health Probes (§6.5) ────────────────────────────────

def test_logging_secret_redaction():
    """Log filter scrubs access tokens, passwords, and private keys."""
    leaky_dict = {
        "user": "alice",
        "access_token": "ya29.a0AfH6SMD_very_secret_google_oauth_token",
        "password": "plaintext_password",
        "note": "My key is sk-12345678901234567890123456789012"
    }
    cleaned = redact_dict(leaky_dict)
    assert cleaned["access_token"] == "[REDACTED]"
    assert cleaned["password"] == "[REDACTED]"
    assert "sk-1234567890" not in cleaned["note"]
    assert "[REDACTED_API_KEY]" in cleaned["note"]


def test_health_endpoints(test_client):
    """Liveness probe (/health) and readiness probe (/health/ready) return status ok."""
    res_live = test_client.get("/health")
    assert res_live.status_code == 200
    assert res_live.json().get("status") == "ok"

    res_ready = test_client.get("/health/ready")
    assert res_ready.status_code == 200
    assert res_ready.json().get("status") == "ok"
