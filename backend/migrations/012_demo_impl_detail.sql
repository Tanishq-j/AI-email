-- Migration 012: Implementation Detail Schema Additions (maileo_spec_demo_and_gateway_implementation_detail.md)

ALTER TABLE demo_sessions ADD COLUMN IF NOT EXISTS id UUID DEFAULT gen_random_uuid();
ALTER TABLE demo_sessions ADD COLUMN IF NOT EXISTS session_token TEXT;
ALTER TABLE demo_sessions ADD COLUMN IF NOT EXISTS organization_id UUID REFERENCES organizations(id);
ALTER TABLE demo_sessions ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';

UPDATE demo_sessions SET session_token = demo_session_id WHERE session_token IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_demo_sessions_id_uniq ON demo_sessions(id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_demo_sessions_token ON demo_sessions(session_token);
CREATE INDEX IF NOT EXISTS idx_demo_sessions_expiry ON demo_sessions(expires_at) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS demo_outbound_allowlist (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel     TEXT NOT NULL,
    target      TEXT NOT NULL,
    label       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (channel, target)
);

ALTER TABLE ingested_messages ADD COLUMN IF NOT EXISTS demo_session_id UUID REFERENCES demo_sessions(id);
ALTER TABLE email_actions     ADD COLUMN IF NOT EXISTS demo_session_id UUID REFERENCES demo_sessions(id);
ALTER TABLE draft_replies     ADD COLUMN IF NOT EXISTS demo_session_id UUID REFERENCES demo_sessions(id);
ALTER TABLE action_requests   ADD COLUMN IF NOT EXISTS demo_session_id UUID REFERENCES demo_sessions(id);

CREATE INDEX IF NOT EXISTS idx_ingested_messages_demo_session ON ingested_messages(demo_session_id) WHERE demo_session_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_email_actions_demo_session     ON email_actions(demo_session_id)     WHERE demo_session_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_draft_replies_demo_session     ON draft_replies(demo_session_id)     WHERE demo_session_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_action_requests_demo_session   ON action_requests(demo_session_id)   WHERE demo_session_id IS NOT NULL;

ALTER TABLE llm_usage ADD COLUMN IF NOT EXISTS provider TEXT;
ALTER TABLE llm_usage ADD COLUMN IF NOT EXISTS model TEXT;
ALTER TABLE llm_usage ADD COLUMN IF NOT EXISTS demo_session_id UUID REFERENCES demo_sessions(id);
ALTER TABLE llm_usage ADD COLUMN IF NOT EXISTS outcome TEXT;
ALTER TABLE llm_usage ADD COLUMN IF NOT EXISTS latency_ms INTEGER;
