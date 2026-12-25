-- Migration 014: Demo RLS/grants parity (ISS-015) and append-only audit_log FK fix (ISS-019)

-- 1. Grants for maileo_app and maileo_system on demo tables
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'maileo_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON demo_sessions TO maileo_app;
        GRANT SELECT ON demo_outbound_allowlist TO maileo_app;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'maileo_system') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON demo_sessions, demo_outbound_allowlist TO maileo_system;
    END IF;
END $$;

-- 2. RLS on demo_sessions (tenant-scoped by organization_id)
ALTER TABLE demo_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE demo_sessions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS demo_sessions_tenant_isolation ON demo_sessions;
DROP POLICY IF EXISTS tenant_isolation ON demo_sessions;
CREATE POLICY tenant_isolation ON demo_sessions
    USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

-- 3. RLS on demo_outbound_allowlist (global read-only allowlist for maileo_app; writes restricted to system/owner)
ALTER TABLE demo_outbound_allowlist ENABLE ROW LEVEL SECURITY;
ALTER TABLE demo_outbound_allowlist FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS demo_allowlist_read ON demo_outbound_allowlist;
CREATE POLICY demo_allowlist_read ON demo_outbound_allowlist
    FOR SELECT
    USING (true);

-- 4. ISS-019: Drop FK ON DELETE SET NULL on audit_log.organization_id so deleting an org
-- does not attempt to UPDATE append-only audit_log rows and trip prevent_audit_log_modification().
DO $$
DECLARE
    fk_name text;
BEGIN
    SELECT c.conname INTO fk_name
    FROM pg_constraint c
    JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
    WHERE c.conrelid = 'public.audit_log'::regclass
      AND c.contype = 'f'
      AND a.attname = 'organization_id'
    LIMIT 1;
    IF fk_name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE public.audit_log DROP CONSTRAINT %I', fk_name);
    END IF;
END $$;
