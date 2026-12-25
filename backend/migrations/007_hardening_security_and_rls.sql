-- Migration 007: Database Roles, Row-Level Security & Append-Only Audit Log (Spec 05 §2, §3)

-- 1. Create Roles (Idempotent)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maileo_app') THEN
        CREATE ROLE maileo_app WITH LOGIN PASSWORD 'maileo_app_secret' NOSUPERUSER NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maileo_system') THEN
        CREATE ROLE maileo_system WITH LOGIN PASSWORD 'maileo_system_secret' NOSUPERUSER BYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maileo_owner') THEN
        CREATE ROLE maileo_owner WITH LOGIN PASSWORD 'maileo_owner_secret' NOSUPERUSER;
    END IF;
END
$$;

-- 2. Audit Log Table (Append-Only per Spec 05 §3.1)
CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID REFERENCES organizations(id) ON DELETE SET NULL,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('user','superadmin','system')),
    action TEXT NOT NULL,
    target_type TEXT,
    target_id TEXT,
    outcome TEXT NOT NULL DEFAULT 'success' CHECK (outcome IN ('success','denied','failed')),
    metadata JSONB NOT NULL DEFAULT '{}',
    request_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_audit_org_time ON audit_log(organization_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action_time ON audit_log(action, created_at DESC);

-- Trigger to prevent UPDATE and DELETE on audit_log
CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only; UPDATE and DELETE are prohibited';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_log_append_only ON audit_log;
CREATE TRIGGER trg_audit_log_append_only
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_log_modification();

-- Privileges on audit_log
REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM maileo_app, maileo_system;

-- Dedicated SECURITY DEFINER purge function for audit retention
CREATE OR REPLACE FUNCTION purge_audit_older_than(days INTEGER)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM audit_log WHERE created_at < now() - (days || ' days')::interval;
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- 3. Grants for maileo_app and maileo_system
DO $$ BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO maileo_app, maileo_system', current_database());
END $$;
GRANT USAGE ON SCHEMA public TO maileo_app, maileo_system;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO maileo_system;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO maileo_system;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    organizations, users, user_profiles, platform_connections,
    gmail_sync_state, ingested_messages, email_actions, draft_replies,
    action_requests, provisioned_workflows, credential_provisioning_log,
    knowledge_base, llm_usage, context_sources, context_documents,
    context_chunks, context_links, context_inbox, context_daily_counters,
    user_context_settings, webhook_endpoints, audit_log
TO maileo_app;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO maileo_app;

-- System-only tables: REVOKE all from maileo_app
REVOKE ALL ON signup_requests, refresh_tokens, system_settings, task_failures FROM maileo_app;

-- 4. Row-Level Security (RLS) on Tenant Tables

-- Organizations table (uses id)
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organizations FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON organizations;
CREATE POLICY tenant_isolation ON organizations
    USING (id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

-- All standard tenant tables (using organization_id)
DO $$
DECLARE
    tbl text;
    tenant_tables text[] := ARRAY[
        'users', 'user_profiles', 'platform_connections',
        'gmail_sync_state', 'ingested_messages', 'email_actions', 'draft_replies',
        'action_requests', 'provisioned_workflows', 'credential_provisioning_log',
        'knowledge_base', 'llm_usage', 'context_sources', 'context_documents',
        'context_chunks', 'context_links', 'context_inbox', 'context_daily_counters',
        'user_context_settings', 'webhook_endpoints', 'audit_log'
    ];
BEGIN
    FOREACH tbl IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I;', tbl);
        EXECUTE format('
            CREATE POLICY tenant_isolation ON %I
                USING (organization_id = NULLIF(current_setting(''app.current_org_id'', true), '''')::uuid)
                WITH CHECK (organization_id = NULLIF(current_setting(''app.current_org_id'', true), '''')::uuid);
        ', tbl);
    END LOOP;
END
$$;
