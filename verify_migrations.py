import os
import sys
import psycopg2
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MIGRATIONS_DIR = BASE_DIR / "backend" / "migrations"
INIT_SQL_PATH = BASE_DIR / "deploy" / "postgres" / "init" / "01_init_roles_and_extensions.sql"

PG_SUPER_URL = os.getenv("PG_SUPER_URL", "postgresql://user:password@localhost:5433/postgres")

BASE_SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS email_actions (
    id SERIAL PRIMARY KEY,
    payload JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    email_received_at TIMESTAMP,
    scheduling_status VARCHAR(50) DEFAULT 'New',
    scheduled_time TIMESTAMP,
    external_event_id VARCHAR(255),
    google_event_id TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS draft_replies (
    id SERIAL PRIMARY KEY,
    email_action_id INTEGER,
    content TEXT,
    recipient TEXT,
    subject TEXT,
    type VARCHAR(50),
    status VARCHAR(50) DEFAULT 'Pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    tags TEXT[],
    reasoning TEXT,
    suggested_slots JSONB DEFAULT '[]'::JSONB
);

CREATE TABLE IF NOT EXISTS knowledge_base (
    id SERIAL PRIMARY KEY,
    content TEXT,
    embedding vector(384)
);

CREATE TABLE IF NOT EXISTS tasks (
    id SERIAL PRIMARY KEY,
    summary TEXT,
    sender TEXT,
    due_date TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_profiles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) DEFAULT 'User',
    tone_preference VARCHAR(100) DEFAULT 'Professional',
    signature TEXT DEFAULT 'Best regards,',
    daily_goal TEXT DEFAULT 'Process and prioritize all urgent signals.',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

ALL_MIGRATION_FILES = [
    "001_multi_tenancy_foundation.sql",
    "002_identity_amendments.sql",
    "003_connections_and_actions.sql",
    "004_async_job_queue.sql",
    "005_llm_reliability_and_usage.sql",
    "006_context_store_and_retrieval.sql",
    "007_hardening_security_and_rls.sql",
    "008_google_consent_ledger.sql",
    "009_notification_channels.sql",
]

def recreate_db(db_name: str):
    conn = psycopg2.connect(PG_SUPER_URL)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);")
    cur.execute(f"CREATE DATABASE {db_name} OWNER \"user\";")
    cur.close()
    conn.close()
    print(f"[DB] Recreated clean database: {db_name}")

def init_base(db_url: str):
    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    cur = conn.cursor()
    # Init extensions and roles
    with open(INIT_SQL_PATH, "r", encoding="utf-8") as f:
        cur.execute(f.read())
    # Init base tables
    cur.execute(BASE_SCHEMA_SQL)
    cur.close()
    conn.close()
    print(f"[Base] Base schema initialized on {db_url}")

def apply_migrations(db_url: str, files, label: str):
    print(f"\n--- Running Migrations for: {label} ---")
    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    cur = conn.cursor()
    for m in files:
        path = MIGRATIONS_DIR / m
        print(f"Applying {m}...")
        with open(path, "r", encoding="utf-8") as f:
            sql = f.read()
            cur.execute(sql)
    cur.close()
    conn.close()
    print(f"--- Migrations successfully applied for {label} ---")

def list_tables(db_url: str):
    conn = psycopg2.connect(db_url)
    cur = conn.cursor()
    cur.execute("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' 
        ORDER BY table_name;
    """)
    tables = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    return tables

def main():
    # 1. Fresh empty DB test: run 001 to 009 from scratch
    fresh_db = "email_intelligence_fresh"
    fresh_url = f"postgresql://user:password@localhost:5433/{fresh_db}"
    recreate_db(fresh_db)
    init_base(fresh_url)
    apply_migrations(fresh_url, ALL_MIGRATION_FILES, "Fresh DB")
    fresh_tables = list_tables(fresh_url)
    print(f"\n[Fresh DB] Total Tables: {len(fresh_tables)}")
    print(f"[Fresh DB] Tables: {fresh_tables}")

    # 2. Migration from a copy of existing database
    copy_db = "email_intelligence_copy"
    copy_url = f"postgresql://user:password@localhost:5433/{copy_db}"
    
    conn = psycopg2.connect(PG_SUPER_URL)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS {copy_db} WITH (FORCE);")
    cur.execute(f"CREATE DATABASE {copy_db} TEMPLATE email_intelligence OWNER \"user\";")
    cur.close()
    conn.close()
    print(f"\n[DB] Cloned existing 'email_intelligence' -> '{copy_db}'")

    # Apply all migrations from 001 to 009 or pending to copy
    # On email_intelligence, 001 was already present; running 002-009 brings it to head
    apply_migrations(copy_url, ALL_MIGRATION_FILES[1:], "Copy DB Upgrade (002-009)")
    copy_tables = list_tables(copy_url)
    print(f"\n[Copy DB] Total Tables after upgrade: {len(copy_tables)}")
    assert fresh_tables == copy_tables, f"Table mismatch: Fresh has {len(fresh_tables)}, Copy has {len(copy_tables)}"
    print(f"[Copy DB] Schema parity verified with Fresh DB! Exactly {len(copy_tables)} tables match.")

    # 3. Bring active main DB 'email_intelligence' to migration 009
    main_db = "email_intelligence"
    main_url = f"postgresql://user:password@localhost:5433/{main_db}"
    apply_migrations(main_url, ALL_MIGRATION_FILES[1:], "Main Active DB Upgrade (002-009)")
    main_tables = list_tables(main_url)
    print(f"\n[Main Active DB] Total Tables: {len(main_tables)}")
    assert main_tables == fresh_tables, f"Main DB mismatch: {len(main_tables)} vs {len(fresh_tables)}"
    print("[Main Active DB] Verified at HEAD (Migration 009).")

if __name__ == "__main__":
    main()
