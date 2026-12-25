"""
Migration 001: Multi-Tenancy Foundation
======================================

This migration establishes the foundation for multi-tenant architecture:
- Creates organizations and users tables
- Creates platform_connections and credential_provisioning_log for credential broker
- Creates idempotency_records for EXECUTE request idempotency
- Adds organization_id and user_id foreign keys to existing tables
- Backfills existing data to a default organization
- Adds indexes for query performance

Run this migration with: python -m migrations.001_multi_tenancy_foundation
"""

import os
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from datetime import datetime
import uuid

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@127.0.0.1:5432/email_intelligence")
print(f"Connecting to: {DATABASE_URL}")


def run_migration():
    """Execute the multi-tenancy foundation migration."""
    
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    cursor = conn.cursor()
    
    print("=" * 60)
    print("Migration 001: Multi-Tenancy Foundation")
    print("=" * 60)
    
    try:
        # ============================================
        # 1. Create new tables
        # ============================================
        
        print("\n[1/8] Creating organizations table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS organizations (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                name TEXT NOT NULL,
                slug TEXT UNIQUE NOT NULL,
                plan_tier TEXT NOT NULL DEFAULT 'trial',
                status TEXT NOT NULL DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        print("[2/8] Creating users table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                organization_id UUID NOT NULL REFERENCES organizations(id),
                email TEXT NOT NULL,
                full_name TEXT,
                google_subject_id TEXT UNIQUE,
                role TEXT NOT NULL DEFAULT 'member',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login_at TIMESTAMP,
                UNIQUE (organization_id, email)
            );
        """)
        
        print("[3/8] Creating platform_connections table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS platform_connections (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                organization_id UUID NOT NULL REFERENCES organizations(id),
                platform TEXT NOT NULL,
                n8n_credential_id TEXT,
                encrypted_access_token BYTEA,
                encrypted_refresh_token BYTEA,
                token_expires_at TIMESTAMP,
                scopes_granted TEXT[],
                connected_by_user_id UUID REFERENCES users(id),
                status TEXT NOT NULL DEFAULT 'active',
                last_refreshed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (organization_id, platform)
            );
        """)
        
        print("[4/8] Creating credential_provisioning_log table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS credential_provisioning_log (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                platform_connection_id UUID NOT NULL REFERENCES platform_connections(id),
                action TEXT NOT NULL,
                n8n_credential_id TEXT,
                triggered_by_request_id UUID,
                error_detail TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        print("[5/8] Creating idempotency_records table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS idempotency_records (
                idempotency_key TEXT PRIMARY KEY,
                request_id UUID NOT NULL,
                status TEXT NOT NULL,
                result JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        print("[6/8] Creating provisioned_workflows table (Pattern B workflow instances)...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS provisioned_workflows (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                organization_id UUID NOT NULL REFERENCES organizations(id),
                action_type TEXT NOT NULL,
                platform TEXT NOT NULL,
                n8n_workflow_id TEXT NOT NULL,
                template_workflow_version TEXT NOT NULL,
                webhook_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (organization_id, action_type, platform)
            );
        """)
        
        # ============================================
        # 2. Add columns to existing tables
        # ============================================
        
        print("\n[6/8] Adding organization_id to existing tables...")
        
        # email_actions
        cursor.execute("""
            ALTER TABLE email_actions
            ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
        """)
        
        # draft_replies
        cursor.execute("""
            ALTER TABLE draft_replies
            ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
        """)
        
        # knowledge_base
        cursor.execute("""
            ALTER TABLE knowledge_base
            ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
        """)
        
        # user_profiles - add both organization_id and user_id
        cursor.execute("""
            ALTER TABLE user_profiles
            ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
        """)
        
        cursor.execute("""
            ALTER TABLE user_profiles
            ADD COLUMN IF NOT EXISTS user_id UUID UNIQUE REFERENCES users(id);
        """)
        
        # ============================================
        # 3. Create default organization
        # ============================================
        
        print("\n[7/8] Creating default organization and user...")
        
        default_org_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO organizations (id, name, slug, plan_tier, status)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (slug) DO NOTHING
            RETURNING id;
        """, (default_org_id, "Default Organization", "default", "standard", "active"))
        
        result = cursor.fetchone()
        if result:
            default_org_id = result[0]
            print(f"  Created default organization: {default_org_id}")
        else:
            # Org already exists, fetch its ID
            cursor.execute("SELECT id FROM organizations WHERE slug = 'default';")
            default_org_id = cursor.fetchone()[0]
            print(f"  Using existing default organization: {default_org_id}")
        
        # Create default user (from existing user_registry.csv data)
        # The CSV has: Tanishq Jain, manager@kitcoek.in
        default_user_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO users (id, organization_id, email, full_name, google_subject_id, role)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (google_subject_id) DO NOTHING
            RETURNING id;
        """, (default_user_id, default_org_id, "tanishq@example.com", "Tanishq Jain", f"default_user_{default_user_id}", "owner"))
        
        result = cursor.fetchone()
        if result:
            default_user_id = result[0]
            print(f"  Created default user: {default_user_id}")
        else:
            # User already exists, fetch ID
            cursor.execute("SELECT id FROM users WHERE email = 'tanishq@example.com' LIMIT 1;")
            result = cursor.fetchone()
            if result:
                default_user_id = result[0]
                print(f"  Using existing default user: {default_user_id}")
            else:
                # Fallback: get any user
                cursor.execute("SELECT id FROM users LIMIT 1;")
                result = cursor.fetchone()
                if result:
                    default_user_id = result[0]
                    print(f"  Using existing user: {default_user_id}")
                else:
                    print("  WARNING: No user found, creating new one...")
                    cursor.execute("""
                        INSERT INTO users (id, organization_id, email, full_name, google_subject_id, role)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING id;
                    """, (default_user_id, default_org_id, "tanishq@example.com", "Tanishq Jain", f"default_user_{default_user_id}", "owner"))
                    default_user_id = cursor.fetchone()[0]
        
        # ============================================
        # 4. Backfill existing data
        # ============================================
        
        print("\n[8/8] Backfilling existing data...")
        
        # Backfill email_actions
        cursor.execute("""
            UPDATE email_actions
            SET organization_id = %s
            WHERE organization_id IS NULL;
        """, (default_org_id,))
        updated = cursor.rowcount
        print(f"  Backfilled {updated} email_actions rows")
        
        # Backfill draft_replies
        cursor.execute("""
            UPDATE draft_replies
            SET organization_id = %s
            WHERE organization_id IS NULL;
        """, (default_org_id,))
        updated = cursor.rowcount
        print(f"  Backfilled {updated} draft_replies rows")
        
        # Backfill knowledge_base
        cursor.execute("""
            UPDATE knowledge_base
            SET organization_id = %s
            WHERE organization_id IS NULL;
        """, (default_org_id,))
        updated = cursor.rowcount
        print(f"  Backfilled {updated} knowledge_base rows")
        
        # Backfill user_profiles (both org_id and user_id)
        cursor.execute("""
            UPDATE user_profiles
            SET organization_id = %s, user_id = %s
            WHERE organization_id IS NULL OR user_id IS NULL;
        """, (default_org_id, default_user_id))
        updated = cursor.rowcount
        print(f"  Backfilled {updated} user_profiles rows")
        
        # ============================================
        # 5. Set columns to NOT NULL
        # ============================================
        
        print("\n[9/9] Setting columns to NOT NULL...")
        
        cursor.execute("""
            ALTER TABLE email_actions
            ALTER COLUMN organization_id SET NOT NULL;
        """)
        print("  email_actions.organization_id = NOT NULL")
        
        cursor.execute("""
            ALTER TABLE draft_replies
            ALTER COLUMN organization_id SET NOT NULL;
        """)
        print("  draft_replies.organization_id = NOT NULL")
        
        cursor.execute("""
            ALTER TABLE knowledge_base
            ALTER COLUMN organization_id SET NOT NULL;
        """)
        print("  knowledge_base.organization_id = NOT NULL")
        
        cursor.execute("""
            ALTER TABLE user_profiles
            ALTER COLUMN organization_id SET NOT NULL,
            ALTER COLUMN user_id SET NOT NULL;
        """)
        print("  user_profiles.organization_id = NOT NULL")
        print("  user_profiles.user_id = NOT NULL")
        
        # ============================================
        # 6. Create indexes for performance
        # ============================================
        
        print("\n[10/10] Creating indexes...")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_email_actions_org_created
            ON email_actions (organization_id, created_at DESC);
        """)
        print("  Created idx_email_actions_org_created")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_draft_replies_org
            ON draft_replies (organization_id);
        """)
        print("  Created idx_draft_replies_org")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_knowledge_base_org
            ON knowledge_base (organization_id);
        """)
        print("  Created idx_knowledge_base_org")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_platform_connections_org_platform
            ON platform_connections (organization_id, platform);
        """)
        print("  Created idx_platform_connections_org_platform")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_credential_provisioning_log_connection
            ON credential_provisioning_log (platform_connection_id);
        """)
        print("  Created idx_credential_provisioning_log_connection")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_provisioned_workflows_org_action
            ON provisioned_workflows (organization_id, action_type);
        """)
        print("  Created idx_provisioned_workflows_org_action")
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_provisioned_workflows_platform
            ON provisioned_workflows (platform);
        """)
        print("  Created idx_provisioned_workflows_platform")
        
        print("\n" + "=" * 60)
        print("✅ Migration 001 completed successfully!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()
