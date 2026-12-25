-- Migration 011: Demo-Mode Session Isolation & Multi-Provider LLM Gateway
CREATE TABLE IF NOT EXISTS demo_sessions (
    demo_session_id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_active_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (now() + INTERVAL '2 hours'),
    sticky_provider TEXT
);

CREATE TABLE IF NOT EXISTS demo_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    demo_session_id TEXT NOT NULL REFERENCES demo_sessions(demo_session_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('inbound_email','inbound_slack','inbound_jira','draft','outbound_action','approval_pending')),
    payload JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','redirected','sent','pending_approval','approved','denied')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_demo_items_session ON demo_items(demo_session_id, created_at DESC);

CREATE TABLE IF NOT EXISTS llm_call_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    demo_session_id TEXT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INT NOT NULL DEFAULT 0,
    completion_tokens INT NOT NULL DEFAULT 0,
    latency_ms INT NOT NULL DEFAULT 0,
    outcome TEXT NOT NULL,
    error_detail TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_llm_call_log_session ON llm_call_log(demo_session_id, created_at DESC);
