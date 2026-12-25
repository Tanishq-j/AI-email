-- Migration 005: LLM Reliability, Usage Logging, and Degraded State (Spec 03b §5, §8)

-- 1. Create llm_usage table
CREATE TABLE IF NOT EXISTS llm_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    user_id UUID REFERENCES users(id),
    request_id UUID,
    task TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT,
    prompt_version TEXT,
    prompt_tokens INT,
    completion_tokens INT,
    latency_ms INT,
    outcome TEXT NOT NULL CHECK (outcome IN ('ok','error','fallback','skipped')),
    error_code TEXT,
    degraded BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_llm_usage_org_time ON llm_usage(organization_id, created_at);

-- 2. Add LLM metadata and degraded flag to email_actions
ALTER TABLE email_actions
    ADD COLUMN IF NOT EXISTS llm_provider TEXT,
    ADD COLUMN IF NOT EXISTS llm_model TEXT,
    ADD COLUMN IF NOT EXISTS prompt_version TEXT,
    ADD COLUMN IF NOT EXISTS degraded BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_email_actions_degraded ON email_actions(degraded);
