-- Migration 008: Google Consent Ledger (Spec 06 §3 F2)
-- Permanent HMAC ledger for distinct Google accounts granting integration consent.
-- Never purged on organization deletion or data retention.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS google_consent_ledger (
    id BIGSERIAL PRIMARY KEY,
    account_hash TEXT UNIQUE NOT NULL,
    first_connected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    mode_at_first TEXT NOT NULL DEFAULT 'production_unverified'
);

-- Backfill existing Google connections if any
INSERT INTO google_consent_ledger (account_hash, first_connected_at, mode_at_first)
SELECT DISTINCT
    encode(hmac(external_account_id::bytea, 'maileo_default_ledger_key'::bytea, 'sha256'::text), 'hex'),
    min(created_at),
    'backfill'
FROM platform_connections
WHERE platform = 'google' AND external_account_id IS NOT NULL AND external_account_id <> ''
GROUP BY external_account_id
ON CONFLICT (account_hash) DO NOTHING;

-- Revoke write from maileo_app; system-only table accessed by system pool or ledger helper
REVOKE ALL ON google_consent_ledger FROM maileo_app;
GRANT SELECT ON google_consent_ledger TO maileo_app;
