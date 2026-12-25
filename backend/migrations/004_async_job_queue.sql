-- Migration 004: Async Job Queue, Dead Letters & Pipeline Idempotency (Spec 03)

-- 1. Gmail sync state next_poll_at
ALTER TABLE gmail_sync_state
    ADD COLUMN IF NOT EXISTS next_poll_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE INDEX IF NOT EXISTS idx_gmail_sync_state_due
    ON gmail_sync_state(next_poll_at);

-- 2. Ingested messages status and tracking
ALTER TABLE ingested_messages
    ADD COLUMN IF NOT EXISTS status VARCHAR(32) NOT NULL DEFAULT 'queued',
    ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS last_error TEXT,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE INDEX IF NOT EXISTS idx_ingested_messages_status
    ON ingested_messages(status, created_at);

-- 3. Email actions processing status, provider message id, and idempotency
ALTER TABLE email_actions
    ADD COLUMN IF NOT EXISTS provider_message_id VARCHAR(255),
    ADD COLUMN IF NOT EXISTS processing_status VARCHAR(32) NOT NULL DEFAULT 'done',
    ADD COLUMN IF NOT EXISTS processing_error TEXT;
CREATE INDEX IF NOT EXISTS idx_email_actions_proc_status
    ON email_actions(processing_status);
CREATE UNIQUE INDEX IF NOT EXISTS uq_email_actions_source_msg
    ON email_actions(source_connection_id, provider_message_id)
    WHERE source_connection_id IS NOT NULL AND provider_message_id IS NOT NULL;

-- 4. Action requests queued_at, next_attempt_at, and source_email_action_id type
ALTER TABLE action_requests
    ADD COLUMN IF NOT EXISTS queued_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ;
ALTER TABLE action_requests
    ALTER COLUMN source_email_action_id TYPE BIGINT USING NULL;
CREATE INDEX IF NOT EXISTS idx_action_requests_next_attempt
    ON action_requests(next_attempt_at)
    WHERE status = 'pending';

-- 5. Dead-letter recording (task_failures)
CREATE TABLE IF NOT EXISTS task_failures (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_name VARCHAR(128) NOT NULL,
    task_id VARCHAR(128) NOT NULL,
    args_json JSONB NOT NULL,
    exception_type VARCHAR(128) NOT NULL,
    exception_message TEXT NOT NULL,
    traceback TEXT,
    organization_id UUID REFERENCES organizations(id),
    connection_id UUID REFERENCES platform_connections(id),
    failed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    resolved_by_user_id UUID REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_task_failures_open
    ON task_failures(failed_at)
    WHERE resolved_at IS NULL;
