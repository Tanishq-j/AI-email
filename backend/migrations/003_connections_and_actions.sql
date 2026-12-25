-- Migration 003: Platform Connections, n8n Executors, Action Requests & Ingestion (Spec 02)

-- Drop old versions if they exist
DROP TABLE IF EXISTS ingested_messages CASCADE;
DROP TABLE IF EXISTS gmail_sync_state CASCADE;
DROP TABLE IF EXISTS action_requests CASCADE;
DROP TABLE IF EXISTS credential_provisioning_log CASCADE;
DROP TABLE IF EXISTS provisioned_workflows CASCADE;
DROP TABLE IF EXISTS platform_connections CASCADE;
DROP TABLE IF EXISTS system_settings CASCADE;
DROP TABLE IF EXISTS idempotency_records CASCADE;

-- 1. platform_connections (Spec 02 §7)
CREATE TABLE platform_connections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    user_id UUID NOT NULL REFERENCES users(id),
    scope TEXT NOT NULL DEFAULT 'user' CHECK (scope IN ('user','org')),
    platform TEXT NOT NULL CHECK (platform IN ('google','slack','jira')),
    external_account_id TEXT,
    external_account_label TEXT,
    capabilities TEXT[] NOT NULL DEFAULT '{}',
    scopes_granted TEXT[] NOT NULL DEFAULT '{}',
    encrypted_access_token BYTEA,
    encrypted_refresh_token BYTEA,
    access_token_expires_at TIMESTAMPTZ,
    consent_granted_at TIMESTAMPTZ NOT NULL,
    refresh_token_hard_expiry_at TIMESTAMPTZ,
    n8n_credential_id TEXT,
    n8n_synced_token_hash TEXT,
    n8n_credential_synced_at TIMESTAMPTZ,
    settings JSONB NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','active','needs_reconnect','error','revoked')),
    status_detail TEXT,
    last_refreshed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_google_user_scope CHECK (platform <> 'google' OR scope = 'user')
);

CREATE UNIQUE INDEX uq_conn_user_platform ON platform_connections(user_id, platform)
    WHERE scope = 'user' AND status <> 'revoked';
CREATE UNIQUE INDEX uq_conn_org_platform ON platform_connections(organization_id, platform)
    WHERE scope = 'org' AND status <> 'revoked';
CREATE UNIQUE INDEX uq_conn_slack_team ON platform_connections(external_account_id)
    WHERE platform = 'slack' AND status <> 'revoked';
CREATE INDEX idx_conn_org ON platform_connections(organization_id);

-- 2. provisioned_workflows (Spec 02 §7)
CREATE TABLE provisioned_workflows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    connection_id UUID NOT NULL REFERENCES platform_connections(id) ON DELETE CASCADE,
    capability TEXT NOT NULL CHECK (capability IN ('gmail','calendar','slack','jira')),
    n8n_workflow_id TEXT NOT NULL,
    template_version TEXT NOT NULL,
    webhook_path TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','stale','error','retired')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (connection_id, capability)
);

-- 3. credential_provisioning_log (Spec 02 §7)
CREATE TABLE credential_provisioning_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    connection_id UUID,
    capability TEXT,
    event TEXT NOT NULL,
    n8n_credential_id TEXT,
    n8n_workflow_id TEXT,
    request_id UUID,
    error_detail TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. action_requests (Spec 02 §7)
CREATE TABLE action_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    user_id UUID NOT NULL REFERENCES users(id),
    connection_id UUID REFERENCES platform_connections(id),
    capability TEXT NOT NULL,
    action TEXT NOT NULL,
    request_type TEXT NOT NULL CHECK (request_type IN ('QUERY','EXECUTE')),
    idempotency_key TEXT NOT NULL,
    source_email_action_id UUID,
    status TEXT NOT NULL CHECK (status IN
        ('pending','dispatched','succeeded','failed','blocked','outcome_unknown')),
    attempt_count INT NOT NULL DEFAULT 0,
    error_code TEXT,
    error_detail TEXT,
    platform_status INT,
    external_ids JSONB,
    retry_after TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    dispatched_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX uq_action_idem ON action_requests(organization_id, idempotency_key)
    WHERE request_type = 'EXECUTE';
CREATE INDEX idx_action_conn ON action_requests(connection_id, created_at);

-- 5. gmail_sync_state (Spec 02 §7)
CREATE TABLE gmail_sync_state (
    connection_id UUID PRIMARY KEY REFERENCES platform_connections(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL,
    history_id TEXT,
    last_polled_at TIMESTAMPTZ,
    last_success_at TIMESTAMPTZ,
    consecutive_failures INT NOT NULL DEFAULT 0,
    last_error TEXT
);

-- 6. ingested_messages (Spec 02 §7)
CREATE TABLE ingested_messages (
    connection_id UUID NOT NULL REFERENCES platform_connections(id) ON DELETE CASCADE,
    gmail_message_id TEXT NOT NULL,
    organization_id UUID NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (connection_id, gmail_message_id)
);

-- 7. system_settings (Spec 02 §7)
CREATE TABLE system_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 8. Alter existing tables
ALTER TABLE email_actions ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id);
ALTER TABLE email_actions ADD COLUMN IF NOT EXISTS source_connection_id UUID REFERENCES platform_connections(id);
ALTER TABLE draft_replies ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id);
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS phone_number VARCHAR(64);

-- Backfill user_id on email_actions and draft_replies from user_profiles/users if null
DO $$
DECLARE
    default_uid UUID;
BEGIN
    SELECT id INTO default_uid FROM users ORDER BY created_at ASC LIMIT 1;
    IF default_uid IS NOT NULL THEN
        UPDATE email_actions SET user_id = default_uid WHERE user_id IS NULL;
        UPDATE draft_replies SET user_id = default_uid WHERE user_id IS NULL;
    END IF;
END $$;
