-- Migration 009: Notification Channels & Criticality Escalation (Spec 02b)
-- Implements contact methods, preferences, escalation policies, alerts, and provider state.

CREATE TABLE IF NOT EXISTS contact_methods (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type TEXT NOT NULL CHECK (type IN ('phone','telegram','webpush')),
    value_enc TEXT NOT NULL,                 -- encrypted phone number | telegram chat id | push subscription JSON
    value_hash TEXT NOT NULL,                -- keyed HMAC-SHA256 hash for uniqueness check without plaintext
    label TEXT,
    verified_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','inactive','removed')),
    status_detail TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, type, value_hash)
);

CREATE TABLE IF NOT EXISTS notification_prefs (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    quiet_start TIME,
    quiet_end TIME,
    critical_bypasses_quiet BOOLEAN NOT NULL DEFAULT TRUE,
    include_summary BOOLEAN NOT NULL DEFAULT FALSE,
    channels JSONB NOT NULL DEFAULT '{"webpush": true, "telegram": true, "sms": false, "voice": false}'::jsonb,
    max_sms_per_day INT DEFAULT 5,
    max_calls_per_day INT DEFAULT 2
);

CREATE TABLE IF NOT EXISTS escalation_policies (
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    level TEXT NOT NULL CHECK (level IN ('low','medium','high','critical')),
    steps JSONB NOT NULL,                    -- [{"channels":["webpush","telegram"],"delay_seconds":0}, ...]
    notify_admins_on_exhausted BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (organization_id, level)
);

CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,               -- e.g. 'email_action'
    source_id TEXT NOT NULL,                 -- e.g. email_action_id
    level TEXT NOT NULL CHECK (level IN ('low','medium','high','critical')),
    dedupe_key TEXT NOT NULL,                -- source_type:source_id:bucket
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','exhausted','cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    acked_at TIMESTAMPTZ,
    acked_via TEXT,
    UNIQUE (organization_id, dedupe_key)
);

CREATE TABLE IF NOT EXISTS alert_deliveries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    alert_id UUID NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
    step_index INT NOT NULL,
    channel TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued','sent','delivered','failed','blocked','outcome_unknown','skipped')),
    provider_ref TEXT,
    error_code TEXT,                         -- sanitized provider error
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (alert_id, step_index, channel)
);

CREATE TABLE IF NOT EXISTS alert_daily_counters (
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day DATE NOT NULL,
    channel TEXT NOT NULL,
    sent INT NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day, channel)
);

CREATE TABLE IF NOT EXISTS channel_provider_state (
    provider TEXT PRIMARY KEY,                -- twilio_sms | twilio_voice | telegram | webpush | android_gateway
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    mode TEXT NOT NULL DEFAULT 'normal' CHECK (mode IN ('normal','limited','disabled')),
    detail TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Seed initial channel_provider_state rows
INSERT INTO channel_provider_state (provider, enabled, mode, detail) VALUES
    ('telegram', true, 'normal', 'Free tier via BotFather'),
    ('webpush', true, 'normal', 'Standard Web Push API with VAPID'),
    ('twilio_sms', false, 'normal', 'Optional Twilio SMS adapter'),
    ('twilio_voice', false, 'normal', 'Optional Twilio Voice adapter'),
    ('android_gateway', false, 'normal', 'Experimental Android SMS gateway')
ON CONFLICT (provider) DO NOTHING;

-- Row Level Security (Spec 05 §2)
ALTER TABLE contact_methods ENABLE ROW LEVEL SECURITY;
ALTER TABLE contact_methods FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS contact_methods_tenant_isolation ON contact_methods;
CREATE POLICY contact_methods_tenant_isolation ON contact_methods
    FOR ALL USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

ALTER TABLE notification_prefs ENABLE ROW LEVEL SECURITY;
ALTER TABLE notification_prefs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS notification_prefs_tenant_isolation ON notification_prefs;
CREATE POLICY notification_prefs_tenant_isolation ON notification_prefs
    FOR ALL USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

ALTER TABLE escalation_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE escalation_policies FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS escalation_policies_tenant_isolation ON escalation_policies;
CREATE POLICY escalation_policies_tenant_isolation ON escalation_policies
    FOR ALL USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

ALTER TABLE alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE alerts FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS alerts_tenant_isolation ON alerts;
CREATE POLICY alerts_tenant_isolation ON alerts
    FOR ALL USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

ALTER TABLE alert_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE alert_deliveries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS alert_deliveries_tenant_isolation ON alert_deliveries;
CREATE POLICY alert_deliveries_tenant_isolation ON alert_deliveries
    FOR ALL USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

ALTER TABLE alert_daily_counters ENABLE ROW LEVEL SECURITY;
ALTER TABLE alert_daily_counters FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS alert_daily_counters_tenant_isolation ON alert_daily_counters;
CREATE POLICY alert_daily_counters_tenant_isolation ON alert_daily_counters
    FOR ALL USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);

-- Permissions for maileo_app
GRANT SELECT, INSERT, UPDATE, DELETE ON contact_methods TO maileo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON notification_prefs TO maileo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON escalation_policies TO maileo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON alerts TO maileo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON alert_deliveries TO maileo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON alert_daily_counters TO maileo_app;

-- channel_provider_state is system_only
REVOKE ALL ON channel_provider_state FROM maileo_app;
GRANT SELECT ON channel_provider_state TO maileo_app;

-- Permissions for maileo_system (007 ran before 009)
GRANT SELECT, INSERT, UPDATE, DELETE ON
    contact_methods,
    notification_prefs,
    escalation_policies,
    alerts,
    alert_deliveries,
    alert_daily_counters,
    channel_provider_state
TO maileo_system;
