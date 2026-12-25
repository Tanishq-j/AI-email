-- Migration 002: Identity Amendments (Spec 01a)
-- Self-Serve Signup Request + Superadmin Approval, User Status, and Minimal Admin Console

-- 1. Add status and superadmin columns to users
ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'users_status_check'
    ) THEN
        ALTER TABLE users ADD CONSTRAINT users_status_check CHECK (status IN ('active', 'suspended'));
    END IF;
END $$;

ALTER TABLE users ADD COLUMN IF NOT EXISTS is_superadmin BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_reason TEXT;

-- 2. Add created_by_user_id to organizations
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS created_by_user_id UUID REFERENCES users(id);

-- 3. Create signup_requests table
CREATE TABLE IF NOT EXISTS signup_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    google_subject_id TEXT NOT NULL,          -- Google `sub` claim (stable identifier)
    email TEXT NOT NULL,
    full_name TEXT,
    picture_url TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected')),
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at TIMESTAMPTZ,
    decided_by_user_id UUID REFERENCES users(id),
    decision_note TEXT,                       -- rejection reason / approval note
    created_user_id UUID REFERENCES users(id),-- set on approval
    created_organization_id UUID REFERENCES organizations(id),
    UNIQUE (google_subject_id)
);

-- 4. Create index on signup_requests status and requested_at
CREATE INDEX IF NOT EXISTS idx_signup_requests_status ON signup_requests(status, requested_at);

-- 5. Create refresh_tokens table (Spec 01 Auth)
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id SERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id),
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, token_hash)
);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens (user_id);

