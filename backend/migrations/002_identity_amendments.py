"""
Migration 002: Identity Amendments (Spec 01a)
=============================================

This migration implements Spec 01a:
- Adds status ('active' / 'suspended') to users
- Adds is_superadmin flag to users
- Adds suspended_at and suspended_reason to users
- Adds created_by_user_id to organizations
- Creates signup_requests table with indexes

Run with: python -m migrations.002_identity_amendments
"""

import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@127.0.0.1:5432/email_intelligence")


def run_migration(db_url: str = None):
    """Execute migration 002."""
    target_url = db_url or DATABASE_URL
    print("=" * 60)
    print("Migration 002: Identity Amendments (Spec 01a)")
    print(f"Connecting to: {target_url}")
    print("=" * 60)
    
    conn = psycopg2.connect(target_url)
    conn.autocommit = True
    cursor = conn.cursor()
    
    try:
        print("[1/4] Adding status, is_superadmin, and suspension columns to users...")
        cursor.execute("""
            ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'users_status_check'
                ) THEN
                    ALTER TABLE users ADD CONSTRAINT users_status_check CHECK (status IN ('active', 'suspended'));
                END IF;
            END $$;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS is_superadmin BOOLEAN NOT NULL DEFAULT FALSE;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_at TIMESTAMPTZ;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_reason TEXT;
        """)

        print("[2/4] Adding created_by_user_id to organizations...")
        cursor.execute("""
            ALTER TABLE organizations ADD COLUMN IF NOT EXISTS created_by_user_id UUID REFERENCES users(id);
        """)

        print("[3/4] Creating signup_requests table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS signup_requests (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                google_subject_id TEXT NOT NULL,
                email TEXT NOT NULL,
                full_name TEXT,
                picture_url TEXT,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
                requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                last_login_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                decided_at TIMESTAMPTZ,
                decided_by_user_id UUID REFERENCES users(id),
                decision_note TEXT,
                created_user_id UUID REFERENCES users(id),
                created_organization_id UUID REFERENCES organizations(id),
                UNIQUE (google_subject_id)
            );
        """)

        print("[4/4] Creating index on signup_requests(status, requested_at)...")
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_signup_requests_status ON signup_requests(status, requested_at);
        """)

        print("=" * 60)
        print("✅ Migration 002 applied successfully!")
        print("=" * 60)
        return True
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()
