-- Postgres Bootstrap: Extensions & Roles (Spec 05 §2, Spec 06 §4)
-- Idempotent initialization script for docker-entrypoint-initdb.d

-- 1. Enable pgvector
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 2. Create Roles Idempotently
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maileo_owner') THEN
        CREATE ROLE maileo_owner WITH LOGIN PASSWORD 'maileo_owner_secret' SUPERUSER;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maileo_system') THEN
        CREATE ROLE maileo_system WITH LOGIN PASSWORD 'maileo_system_secret' NOSUPERUSER BYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maileo_app') THEN
        CREATE ROLE maileo_app WITH LOGIN PASSWORD 'maileo_app_secret' NOSUPERUSER NOBYPASSRLS;
    END IF;
END
$$;
