-- Migration for provisioned_workflows table (Spec 01 §3.4a Pattern B)
-- This table tracks per-org duplicated workflow instances in n8n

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

-- Index for lookups by org + action type (guarded because 003 recreates table without action_type)
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'provisioned_workflows'
          AND column_name = 'action_type'
    ) THEN
        CREATE INDEX IF NOT EXISTS idx_provisioned_workflows_org_action ON provisioned_workflows (organization_id, action_type);
    END IF;
END $$;
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'provisioned_workflows'
          AND column_name = 'platform'
    ) THEN
        CREATE INDEX IF NOT EXISTS idx_provisioned_workflows_platform ON provisioned_workflows (platform);
    END IF;
END $$;