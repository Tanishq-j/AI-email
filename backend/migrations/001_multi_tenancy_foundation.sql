-- Migration 001: Multi-Tenancy Foundation
-- Run with: docker exec ai-email-solution-db-1 psql -U user -d email_intelligence -f /path/to/001_multi_tenancy_foundation.sql

-- Create organizations table
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    plan_tier TEXT NOT NULL DEFAULT 'trial',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create users table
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

-- Create platform_connections table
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

-- Create credential_provisioning_log table
CREATE TABLE IF NOT EXISTS credential_provisioning_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform_connection_id UUID NOT NULL REFERENCES platform_connections(id),
    action TEXT NOT NULL,
    n8n_credential_id TEXT,
    triggered_by_request_id UUID,
    error_detail TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create idempotency_records table
CREATE TABLE IF NOT EXISTS idempotency_records (
    idempotency_key TEXT PRIMARY KEY,
    request_id UUID NOT NULL,
    status TEXT NOT NULL,
    result JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Add organization_id to existing tables
ALTER TABLE email_actions ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
ALTER TABLE draft_replies ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
ALTER TABLE knowledge_base ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS user_id UUID UNIQUE REFERENCES users(id);

-- Create default organization
INSERT INTO organizations (name, slug, plan_tier, status)
VALUES ('Default Organization', 'default', 'standard', 'active')
ON CONFLICT (slug) DO NOTHING;

-- Get default org ID and create default user
DO $$
DECLARE
    default_org_id UUID;
    default_user_id UUID;
BEGIN
    SELECT id INTO default_org_id FROM organizations WHERE slug = 'default' LIMIT 1;
    
    -- Create default user
    INSERT INTO users (organization_id, email, full_name, google_subject_id, role)
    VALUES (default_org_id, 'tanishq@example.com', 'Tanishq Jain', 'default_user', 'owner')
    ON CONFLICT (google_subject_id) DO NOTHING
    RETURNING id INTO default_user_id;
    
    -- If insert failed (user exists), fetch existing
    IF default_user_id IS NULL THEN
        SELECT id INTO default_user_id FROM users WHERE email = 'tanishq@example.com' LIMIT 1;
    END IF;
    
    -- Backfill existing data
    UPDATE email_actions SET organization_id = default_org_id WHERE organization_id IS NULL;
    UPDATE draft_replies SET organization_id = default_org_id WHERE organization_id IS NULL;
    UPDATE knowledge_base SET organization_id = default_org_id WHERE organization_id IS NULL;
    UPDATE user_profiles SET organization_id = default_org_id, user_id = default_user_id WHERE organization_id IS NULL OR user_id IS NULL;
    
    -- Set columns to NOT NULL
    ALTER TABLE email_actions ALTER COLUMN organization_id SET NOT NULL;
    ALTER TABLE draft_replies ALTER COLUMN organization_id SET NOT NULL;
    ALTER TABLE knowledge_base ALTER COLUMN organization_id SET NOT NULL;
    ALTER TABLE user_profiles ALTER COLUMN organization_id SET NOT NULL;
    ALTER TABLE user_profiles ALTER COLUMN user_id SET NOT NULL;
END $$;

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_email_actions_org_created ON email_actions (organization_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_draft_replies_org ON draft_replies (organization_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_base_org ON knowledge_base (organization_id);
CREATE INDEX IF NOT EXISTS idx_platform_connections_org_platform ON platform_connections (organization_id, platform);
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'credential_provisioning_log' AND column_name = 'platform_connection_id'
    ) THEN
        CREATE INDEX IF NOT EXISTS idx_credential_provisioning_log_connection ON credential_provisioning_log (platform_connection_id);
    END IF;
END $$;
