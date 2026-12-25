# System Pool Usage Allowlist (Spec 05 §2.3)

The system connection pool (`SYSTEM_DATABASE_URL` / `get_system_connection()`) connects as the `maileo_system` role, which bypasses Row-Level Security (`BYPASSRLS`). 

To protect tenant isolation, imports of the system connection pool are strictly limited to the allowlisted modules below. A guard test (`test_system_pool_imports`) enforces this allowlist.

---

## 1. Allowlisted Modules & Justification

| Module Path | Purpose / Justification |
| :--- | :--- |
| `app.auth.routes` | Pre-tenant authentication flows: user signup, login, session token validation, and passwordless exchanges before an organization context is known. |
| `app.admin.routes` | Superadmin console endpoints: approval of signup requests, cross-tenant system metrics, user suspension, and global queue inspection. |
| `app.context.routes` | Webhook ingestion endpoints (`/webhooks/slack/events`, `/webhooks/jira/{token}`) that resolve the target organization from incoming provider identifiers. |
| `app.database` | Connection pool definitions (`get_db_connection`, `get_system_connection`, `tenant_session`). |
| `app.cli` | Administrative CLI harness operations, migration helpers, evaluation scripts, and cryptographic key rotation. |
| `app.queue.tasks.maintenance` | Daily Celery beat retention purges, sweeper tasks, and organization deletion executors scanning across organizations. |
| `app.queue.tasks.gmail_poller` | Background mail poller resolving sync tokens across all connected organizations. |
| `app.audit` | Centralized audit log helper writing platform-level events (`organization_id = NULL`). |

---

## 2. Prohibited Usage

Any other module—including business logic nodes, ingestion handlers, draft generation, and researcher RAG—**must use `tenant_session(org_id)` or `get_db_connection()`** under the active tenant context.
