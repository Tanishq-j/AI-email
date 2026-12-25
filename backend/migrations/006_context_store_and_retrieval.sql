-- Migration 006: Unified Context Store, Ingestion & Retrieval (Spec 04 §6)

-- 1. context_sources
CREATE TABLE IF NOT EXISTS context_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    connection_id UUID REFERENCES platform_connections(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('gmail','slack_channel','jira_project','upload')),
    external_id TEXT,                       -- slack channel id | jira project key | NULL (gmail/upload)
    display_name TEXT,
    visibility TEXT NOT NULL CHECK (visibility IN ('private_user','org')),
    owner_user_id UUID REFERENCES users(id) ON DELETE SET NULL, -- required when visibility='private_user'
    mode TEXT NOT NULL DEFAULT 'stored' CHECK (mode IN ('stored','transient')),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL DEFAULT 'pending_backfill'
        CHECK (status IN ('pending_backfill','active','paused','error','removed')),
    status_detail TEXT,
    backfill_cursor TEXT,
    backfill_done_at TIMESTAMPTZ,
    last_event_at TIMESTAMPTZ,
    consent_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    consent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ctx_source_ext ON context_sources(organization_id, source_type, external_id)
    WHERE source_type IN ('slack_channel','jira_project') AND status <> 'removed';

CREATE UNIQUE INDEX IF NOT EXISTS uq_ctx_source_gmail ON context_sources(connection_id)
    WHERE source_type = 'gmail' AND status <> 'removed';

-- 2. context_documents
CREATE TABLE IF NOT EXISTS context_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    source_id UUID NOT NULL REFERENCES context_sources(id) ON DELETE CASCADE,
    visibility TEXT NOT NULL CHECK (visibility IN ('private_user','org')),
    owner_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('email','slack_message','jira_issue','jira_comment','upload')),
    external_id TEXT NOT NULL,
    thread_key TEXT,
    title_enc TEXT,
    content_enc TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    url TEXT,
    occurred_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}',
    UNIQUE (source_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_ctx_docs_org_vis ON context_documents(organization_id, visibility, owner_user_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_ctx_docs_expiry ON context_documents(expires_at) WHERE expires_at IS NOT NULL;

-- 3. context_chunks
-- Uses FLOAT8[] as portable storage compatible with or without pgvector
CREATE TABLE IF NOT EXISTS context_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES context_documents(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    visibility TEXT NOT NULL,
    owner_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    chunk_index INT NOT NULL,
    content_enc TEXT NOT NULL,
    token_count INT,
    embedding FLOAT8[] NOT NULL,
    embedding_model TEXT NOT NULL,
    occurred_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_ctx_chunks_filter ON context_chunks(organization_id, visibility, owner_user_id, source_type, occurred_at DESC);

-- 4. context_links
CREATE TABLE IF NOT EXISTS context_links (
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    from_document_id UUID NOT NULL REFERENCES context_documents(id) ON DELETE CASCADE,
    to_document_id UUID NOT NULL REFERENCES context_documents(id) ON DELETE CASCADE,
    reason TEXT NOT NULL CHECK (reason IN ('jira_key','url','thread')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (from_document_id, to_document_id, reason)
);

-- 5. context_inbox (short-lived landing table for webhook events)
CREATE TABLE IF NOT EXISTS context_inbox (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    source_id UUID REFERENCES context_sources(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('slack','jira')),
    event_key TEXT NOT NULL,
    payload_enc TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','processing','done','failed')),
    attempts INT NOT NULL DEFAULT 0,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (platform, event_key)
);

-- 6. webhook_endpoints
CREATE TABLE IF NOT EXISTS webhook_endpoints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    connection_id UUID NOT NULL REFERENCES platform_connections(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('slack','jira')),
    token_hash TEXT UNIQUE,
    jira_webhook_ids TEXT[],
    expires_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','expired','error','removed')),
    last_received_at TIMESTAMPTZ,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. context_daily_counters
CREATE TABLE IF NOT EXISTS context_daily_counters (
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    day DATE NOT NULL,
    source_type TEXT NOT NULL,
    docs INT NOT NULL DEFAULT 0,
    chunks INT NOT NULL DEFAULT 0,
    dropped INT NOT NULL DEFAULT 0,
    PRIMARY KEY (organization_id, day, source_type)
);

-- 8. Extend email_actions with context metadata
ALTER TABLE email_actions
    ADD COLUMN IF NOT EXISTS context_refs JSONB,
    ADD COLUMN IF NOT EXISTS context_status TEXT CHECK (context_status IN ('ok','none','unavailable'));

-- User preference for email context
CREATE TABLE IF NOT EXISTS user_context_settings (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    gmail_context_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
