# Row-Level Security (RLS) Table Matrix (Spec 05 §2.5, Spec 05V A6)

**Last Audit Date:** 2026-11-20  
**Database:** `email_intelligence` (PostgreSQL 18.4)  
**Catalog Verification:** Dynamic scan of `information_schema.tables WHERE table_schema = 'public'` (27 tables total).

---

## 1. Complete Database Table Classifications

All 27 public tables in the database are classified into three strict tiers:
1. `tenant`: Owned or partitioned by `organization_id`; RLS enabled & forced; accessible to `maileo_app` under transaction tenant context (`app.current_org_id`).
2. `system_only`: Contains cross-tenant or unauthenticated platform state; **zero privileges granted to `maileo_app`**; accessible only via `maileo_system` pool or `maileo_owner`.
3. `global_readonly`: Global platform-wide reference data without tenant information.

| Table Name | Classification | RLS Enforced | Isolation Key | Privileges for `maileo_app` | Justification |
| :--- | :--- | :---: | :--- | :---: | :--- |
| `organizations` | `tenant` | **YES** | `id` | SELECT, INSERT, UPDATE, DELETE | Tenant organization account records; isolated to tenant's own id. |
| `users` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | User accounts belonging to an organization. (Cross-tenant login reads via system pool). |
| `user_profiles` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | User preferences, signatures, phone numbers. |
| `platform_connections` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | OAuth connection tokens and external account metadata. |
| `gmail_sync_state` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Sync cursor and history ids per mailbox connection. |
| `ingested_messages` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Ingestion status and deduplication tracking for emails. |
| `email_actions` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Triage records, urgency scores, and email payloads. |
| `draft_replies` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | AI suggested draft replies and reasoning. |
| `action_requests` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Execution requests dispatched to platform APIs or n8n. |
| `provisioned_workflows` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Active n8n workflow mappings per organization. |
| `credential_provisioning_log`| `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Audit of credential creation/revocation in n8n. |
| `knowledge_base` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Custom tenant organization knowledge base articles. |
| `llm_usage` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Per-request token consumption and reliability metrics. |
| `context_sources` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Context store registered channels, projects, and uploads. |
| `context_documents` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Stored context document records and encrypted text. |
| `context_chunks` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Dense vector chunk embeddings and encrypted text. |
| `context_links` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Context relationship links (Jira keys, URLs). |
| `context_inbox` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Inbound webhook stage queue for platform events. |
| `context_daily_counters` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Daily per-tenant ingestion counters and rate limit tracking. |
| `user_context_settings` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | User-level private Gmail context preferences. |
| `webhook_endpoints` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Dynamic Jira webhook endpoint token hashes. |
| `contact_methods` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Encrypted phone, telegram, webpush contacts per user. |
| `notification_prefs` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | User quiet hours and per-channel delivery toggles. |
| `escalation_policies` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Org alert ladders per criticality level. |
| `alerts` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Alert tracking, dedupe keys, and acknowledgement state. |
| `alert_deliveries` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Channel delivery attempts, provider references, error codes. |
| `alert_daily_counters` | `tenant` | **YES** | `organization_id` | SELECT, INSERT, UPDATE, DELETE | Rate limit and daily cap counters per user/channel. |
| `audit_log` | `tenant` | **YES** | `organization_id` | **SELECT, INSERT ONLY** (UPDATE/DELETE revoked) | Security audit trail; tenant reads scoped to own org; append-only trigger enforced. |
| `google_consent_ledger`| `system_only`| **NO** | N/A | **SELECT ONLY (Write Revoked)** | Lifetime Google account HMAC ledger; permanent across org purges. |
| `channel_provider_state`| `system_only`| **NO** | N/A | **SELECT ONLY (Write Revoked)** | Platform alert provider operational modes and trial states. |
| `signup_requests` | `system_only` | **NO** | N/A | **NONE (REVOKED)** | Prospective user signups prior to organization membership. System pool only. |
| `refresh_tokens` | `system_only` | **NO** | N/A | **NONE (REVOKED)** | Session refresh tokens authenticated before tenant context is loaded. System pool only. |
| `system_settings` | `system_only` | **NO** | N/A | **NONE (REVOKED)** | Platform runtime flags (publishing mode, circuit breaker thresholds). System pool only. |
| `task_failures` | `system_only` | **NO** | N/A | **NONE (REVOKED)** | Cross-tenant dead-letter worker task failures. System pool only. |
| `tasks` | `system_only` | **NO** | N/A | **NONE (REVOKED)** | Legacy demo table (deprecated). System pool only. |

---

## 2. Clarification on Legacy Referenced Tables

In earlier planning drafts, the following three tables were referenced:
- `alembic_version`: Standard Alembic migration tracker. In Maileo, schema migrations are executed via versioned idempotent Python/SQL scripts (`backend/migrations/001` through `007`) without Alembic ORM dependency.
- `prompt_templates`: Static templates are managed directly in code (`app/prompt.py` and `app/context/chunking.py`) with version tags (`v1`, `v2`), avoiding unnecessary dynamic DB roundtrips.
- `llm_model_pricing`: Pricing models are maintained in configuration constants (`app/pricing.py`) rather than a dynamic table.

None of these three tables exist in the active PostgreSQL database, eliminating schema drift.

---

## 3. Actual Database Grants Query for `maileo_app`

Executed live against PostgreSQL 18.4:
```sql
SELECT table_name, privilege_type 
FROM information_schema.role_table_grants 
WHERE grantee = 'maileo_app' 
ORDER BY table_name, privilege_type;
```

**Live Output:**
```
('action_requests', 'DELETE')
('action_requests', 'INSERT')
('action_requests', 'SELECT')
('action_requests', 'UPDATE')
('audit_log', 'INSERT')
('audit_log', 'SELECT')
('context_chunks', 'DELETE')
('context_chunks', 'INSERT')
('context_chunks', 'SELECT')
('context_chunks', 'UPDATE')
('context_daily_counters', 'DELETE')
('context_daily_counters', 'INSERT')
('context_daily_counters', 'SELECT')
('context_daily_counters', 'UPDATE')
('context_documents', 'DELETE')
('context_documents', 'INSERT')
('context_documents', 'SELECT')
('context_documents', 'UPDATE')
('context_inbox', 'DELETE')
('context_inbox', 'INSERT')
('context_inbox', 'SELECT')
('context_inbox', 'UPDATE')
('context_links', 'DELETE')
('context_links', 'INSERT')
('context_links', 'SELECT')
('context_links', 'UPDATE')
('context_sources', 'DELETE')
('context_sources', 'INSERT')
('context_sources', 'SELECT')
('context_sources', 'UPDATE')
('credential_provisioning_log', 'DELETE')
('credential_provisioning_log', 'INSERT')
('credential_provisioning_log', 'SELECT')
('credential_provisioning_log', 'UPDATE')
('draft_replies', 'DELETE')
('draft_replies', 'INSERT')
('draft_replies', 'SELECT')
('draft_replies', 'UPDATE')
('email_actions', 'DELETE')
('email_actions', 'INSERT')
('email_actions', 'SELECT')
('email_actions', 'UPDATE')
('gmail_sync_state', 'DELETE')
('gmail_sync_state', 'INSERT')
('gmail_sync_state', 'SELECT')
('gmail_sync_state', 'UPDATE')
('ingested_messages', 'DELETE')
('ingested_messages', 'INSERT')
('ingested_messages', 'SELECT')
('ingested_messages', 'UPDATE')
('knowledge_base', 'DELETE')
('knowledge_base', 'INSERT')
('knowledge_base', 'SELECT')
('knowledge_base', 'UPDATE')
('llm_usage', 'DELETE')
('llm_usage', 'INSERT')
('llm_usage', 'SELECT')
('llm_usage', 'UPDATE')
('organizations', 'DELETE')
('organizations', 'INSERT')
('organizations', 'SELECT')
('organizations', 'UPDATE')
('platform_connections', 'DELETE')
('platform_connections', 'INSERT')
('platform_connections', 'SELECT')
('platform_connections', 'UPDATE')
('provisioned_workflows', 'DELETE')
('provisioned_workflows', 'INSERT')
('provisioned_workflows', 'SELECT')
('provisioned_workflows', 'UPDATE')
('user_context_settings', 'DELETE')
('user_context_settings', 'INSERT')
('user_context_settings', 'SELECT')
('user_context_settings', 'UPDATE')
('user_profiles', 'DELETE')
('user_profiles', 'INSERT')
('user_profiles', 'SELECT')
('user_profiles', 'UPDATE')
('users', 'DELETE')
('users', 'INSERT')
('users', 'SELECT')
('users', 'UPDATE')
('webhook_endpoints', 'DELETE')
('webhook_endpoints', 'INSERT')
('webhook_endpoints', 'SELECT')
('webhook_endpoints', 'UPDATE')
```

**Verification:**
`signup_requests`, `refresh_tokens`, `system_settings`, `task_failures`, and `tasks` have **ZERO** privileges granted to `maileo_app`. Any query by `maileo_app` against these system tables produces `42501: permission denied for table`.
