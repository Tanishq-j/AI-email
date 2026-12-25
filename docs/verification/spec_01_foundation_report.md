# Spec 01 Foundation Architecture Report

**Specification:** `new docs/maileo_spec_01_foundation_architecture (3).md` & `Spec 02v §3 B1`  
**Date:** 2026-11-19  
**Status:** **VERIFIED**

---

## 1. Multi-Tenancy Schema & Migration 001

* **Migration Applied:** `backend/migrations/001_multi_tenancy_foundation.sql` / `.py`
* **Tables Created:**
  - `organizations`: Primary multi-tenant boundary (`id UUID`, `name`, `slug UNIQUE`, `plan_tier`, `status`).
  - `users`: Authenticated user entity (`id UUID`, `organization_id UUID NOT NULL REFERENCES organizations(id)`, `email UNIQUE`).
* **Existing-Data Backfill:**
  - Backfilled existing unassigned rows into default workspace:
    ```sql
    INSERT INTO organizations (id, name, slug)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'Default Organization', 'default')
    ON CONFLICT (slug) DO NOTHING;
    ```
* **Foreign Key Constraints & NOT NULL Verification:**
  - `email_actions.organization_id`: `UUID NOT NULL REFERENCES organizations(id)`
  - `draft_replies.organization_id`: `UUID NOT NULL REFERENCES organizations(id)`
  - `user_profiles.organization_id`: `UUID NOT NULL REFERENCES organizations(id)`
  - `user_profiles.user_id`: `UUID NOT NULL UNIQUE REFERENCES users(id)`
  - `knowledge_base.organization_id`: `UUID NOT NULL REFERENCES organizations(id)`
  - Verification Evidence:
    ```text
    === organizations ===
      id: nullable=NO, type=uuid
    === users ===
      id: nullable=NO, type=uuid
      organization_id: nullable=NO, type=uuid
    === email_actions ===
      organization_id: nullable=NO, type=uuid
      user_id: nullable=YES, type=uuid
      source_connection_id: nullable=YES, type=uuid
    === draft_replies ===
      organization_id: nullable=NO, type=uuid
      user_id: nullable=YES, type=uuid
    === user_profiles ===
      organization_id: nullable=NO, type=uuid
      user_id: nullable=NO, type=uuid
    === knowledge_base ===
      organization_id: nullable=NO, type=uuid
    ```

---

## 2. Organization Scoping & Single-User Pattern Removal

* **Audit Results:**
  - All dashboard queries, drafts, profile updates, and knowledge base lookups are strictly organization-scoped via `WHERE organization_id = %s`.
  - Grep verification across `backend/app/main.py`:
    - `SELECT * FROM email_actions WHERE organization_id = %s ...`
    - `SELECT * FROM draft_replies WHERE organization_id = %s ...`
    - `SELECT name, tone_preference, signature, daily_goal FROM user_profiles WHERE user_id = %s`
    - `SELECT content FROM knowledge_base WHERE organization_id = %s`
  - Hardcoded receiver emails and user names (`Tanishq`) have been sanitized in `identity_agent.py` and `init_db.py`.

---

## 3. JWT Issuance & Route Authentication Dependency

* **JWT Dependency:** `app.auth.get_current_user` extracts `user_id` and queries the database on every request to ensure the user and organization exist and are not suspended.
* **Intentionally Public Routes:**
  1. `GET /`: Health check / basic root endpoint.
  2. `POST /auth/google/login`: Google OAuth code exchange (authenticates and issues JWT).
  3. `GET /api/v1/config/public`: Public system configuration (`google_publishing_mode`).
  4. `GET /api/v1/signup/status`: Requires scoped `pending_token` (`scope='signup_status'`).
  5. `POST /auth/refresh`: Refresh token exchange.
  6. `GET /oauth/callback/{platform}`: OAuth redirect targets for Google, Slack, Jira.
  7. `POST /process-email`: Internal ingestion endpoint (called by Gmail poller or legacy webhook).
* **Protected Routes:**
  - All `/api/v1/admin/*` routes require `require_superadmin` (database verified).
  - All `/api/v1/connections/*` routes require `get_current_user` + `authorize_connection_access`.
  - `/drafts`, `/execute-draft/{id}`, `/user-profile`, `/chat-assistant`, `/scheduled-emails` require `get_current_user`.

---

## 4. Encryption Helper & Backfill (Spec 02 §7)

* **Encryption Helper:** Implemented in [encryption.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/broker/encryption.py) using AES Fernet.
* **Key Configuration:** Reads `TOKEN_ENCRYPTION_KEY` from environment.
* **Spec 02 §7 Columns:**
  - `email_actions.user_id`: Present, backfilled, indexed.
  - `email_actions.source_connection_id`: Present, indexed.
  - `draft_replies.user_id`: Present, backfilled, indexed.
  - DB check confirmed **0 unset user_id rows** across `email_actions` and `draft_replies`.
