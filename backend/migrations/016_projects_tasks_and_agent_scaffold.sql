-- Migration 016: Projects, Tasks, Schedule Items, Project Source Links & RLS (Multi-Agent Phase 1)

-- Drop deprecated empty legacy tasks table from init_db.py (approved by operator)
DROP TABLE IF EXISTS tasks CASCADE;

-- 1. projects
CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    creation_source TEXT NOT NULL DEFAULT 'auto' CHECK (creation_source IN ('auto', 'manual')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_projects_org_status ON projects(organization_id, status);

-- 2. tasks
CREATE TABLE tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'in_progress', 'done', 'blocked')),
    due_date TIMESTAMPTZ,
    source_type TEXT NOT NULL CHECK (source_type IN ('email', 'slack', 'jira')),
    source_reference JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tasks_org_project_status ON tasks(organization_id, project_id, status);

-- 3. schedule_items
CREATE TABLE schedule_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    task_id UUID REFERENCES tasks(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    scheduled_for TIMESTAMPTZ NOT NULL,
    duration_minutes INTEGER CHECK (duration_minutes IS NULL OR duration_minutes > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_schedule_items_org_project_time ON schedule_items(organization_id, project_id, scheduled_for);

-- 4. project_source_links
CREATE TABLE project_source_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('email', 'slack', 'jira')),
    source_reference JSONB NOT NULL,
    mapped_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    mapping_confidence NUMERIC(4, 3),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_project_source_links_org_project ON project_source_links(organization_id, project_id, source_type);

-- 5. Row-Level Security (RLS) & Grants for maileo_app and maileo_system
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY['projects', 'tasks', 'schedule_items', 'project_source_links']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', tbl);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %I '
            'USING (organization_id = NULLIF(current_setting(''app.current_org_id'', true), '''')::uuid) '
            'WITH CHECK (organization_id = NULLIF(current_setting(''app.current_org_id'', true), '''')::uuid)',
            tbl
        );
    END LOOP;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'maileo_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON projects, tasks, schedule_items, project_source_links TO maileo_app;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'maileo_system') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON projects, tasks, schedule_items, project_source_links TO maileo_system;
    END IF;
END $$;

-- 6. Record migration in schema_migrations if present
DO $$ BEGIN
    IF to_regclass('public.schema_migrations') IS NOT NULL THEN
        INSERT INTO schema_migrations (filename)
        VALUES ('016_projects_tasks_and_agent_scaffold.sql')
        ON CONFLICT (filename) DO NOTHING;
    END IF;
END $$;
