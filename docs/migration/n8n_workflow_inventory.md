# n8n Legacy Workflow Inventory

This inventory documents all legacy n8n workflows present in the repository prior to Spec 02 implementation, cataloguing their purpose, triggers, external calls, embedded business logic, platforms touched, and migration targets.

---

## 1. Inventory Summary

| Workflow File | Purpose | Trigger | External Calls | Embedded Business Logic | Platforms Touched | Migration Target |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `Draft Execution.json` | Send approved email replies and mark draft 'Executed' | Webhook (`execute-draft`) | Gmail Send (`users.messages.send`), Postgres `draft_replies` UPDATE | None (direct execution) | Google (Gmail), Postgres | `executor` (Replaced by `send_email` dispatcher action) |
| `Master Meeting Controller.json` | Slot hunting, calendar scheduling, conflict checks, and proposal drafts | Webhook (`meeting-logic`) | Google Calendar (`events.list`, `events.insert`, `events.delete`), Postgres `user_profiles`, `draft_replies`, `email_actions`, Backend webhook HTTP | "3-Day Probe" slot algorithm (09:00-18:00 IST), conflict checking, cancellation draft formatting | Google (Calendar), Postgres, FastAPI backend | `python` (Slot logic ported to `app.scheduling.slots`, execution to dispatcher) |
| `Post Urgent_Fire_v2.json` | Multi-channel urgent alert escalation | Webhook (`urgent-fire`) | Slack (`chat.postMessage`), Jira (`issue.create`), Twilio (Call/SMS), Postgres | Switch nodes on urgency score & confidence, Slack/Jira message formatting | Slack, Jira, Twilio, Postgres | `executor` (Slack/Jira via dispatcher) + `defer` (Twilio escalation preserved for superadmin) |
| `Vision Main Automation - FINAL FIX (3).json` | Gmail inbox polling and multimodal attachment parsing | Gmail Trigger (polling) | Gmail attachments API, Gemini LLM, Postgres, Backend `/process-email` | Attachment extraction, branching on image/document type | Google (Gmail), Gemini, Postgres, Backend | `python` (Inbox polling ported to `app.ingestion.gmail_poller`) |
| `Migration Workflow.json` | One-off historical message backfill utility | Manual trigger | Gmail API, Postgres | One-off migration looping | Google (Gmail), Postgres | `retire` |

---

## 2. Target Legend

- **`executor`**: Replaced by a call through the Python dispatcher (`N8nExecutor` thin proxy).
- **`python`**: Business logic ported into Python backend code.
- **`defer`**: Depends on out-of-scope services (Twilio escalation governed by Spec 02b and flag `LEGACY_TWILIO_ESCALATION_ENABLED`).
- **`retire`**: One-off/migration helper no longer needed.
