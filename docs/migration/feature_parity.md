# Feature Parity Matrix (Spec 02)

This matrix verifies the status of every user-visible feature between the legacy n8n architecture and the Spec 02 Python/Broker architecture.

---

| Feature | Legacy Implementation | Spec 02 Implementation | Status | Verification Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **Email Intake & Normalization** | `Vision Main Automation` Gmail trigger node | `app.ingestion.gmail_poller` history-based polling + `process_incoming_email` | Parity Verified | `test_spec_02_ingestion.py` (history delta, dedup, profile bootstrap) |
| **Email Classification & Brain** | LangGraph invoked from `/process-email` | LangGraph invoked in-process by `process_incoming_email` | Parity Verified | `process_incoming_email` with multi-tenant user profile lookup |
| **Candidate Slot Hunting** | JavaScript code node in `Master Meeting Controller` | Python pure function `compute_candidate_slots` in `app.scheduling.slots` | Parity Verified | `test_spec_02_slots.py` (empty calendar, busy day, working hours, timezone) |
| **Calendar Event Creation** | Google Calendar node in `Master Meeting Controller` | Dispatcher `calendar:create_event` with deterministic event ID | Parity Verified | `test_spec_02_dispatcher.py` (`build_calendar_create_event`, 409 idempotency) |
| **Reply Draft Execution** | `Draft Execution.json` sending via hardcoded OAuth credential | Dispatcher `gmail:send_email` with MIME building & n8n thin proxy | Parity Verified | `test_spec_02_dispatcher.py` (`build_gmail_send_email`, CRLF injection checks) |
| **Urgent Escalation (Slack)** | Slack node in `Post Urgent_Fire_v2.json` | Dispatcher `slack:post_message` with channel settings | Parity Verified | `test_spec_02_dispatcher.py`, `test_spec_02_connections_router.py` |
| **Urgent Escalation (Jira)** | Jira node in `Post Urgent_Fire_v2.json` | Dispatcher `jira:create_issue` with ADF formatting | Parity Verified | `test_spec_02_dispatcher.py` (`text_to_adf`, `build_jira_create_issue`) |
| **Twilio SMS / Voice Escalation** | Twilio node in `Post Urgent_Fire_v2.json` | Retained under `n8n/legacy/`, gated by `LEGACY_TWILIO_ESCALATION_ENABLED` for superadmin | Deferred | Spec 02 §20 (O2); dedicated redesign in Spec 02b |
| **Multi-Tenant Credentials** | Global static credentials stored in n8n | Encrypted storage in Postgres + just-in-time synchronization via Token Broker | Parity Verified | `test_spec_02_broker_and_n8n.py` (Fernet, rotating Jira tokens, mutex lock) |
| **Cross-User & Cross-Org Isolation** | None (single-tenant assumption) | Strict ownership verification & 404 enforcement on all connection routes | Parity Verified | `test_spec_02_connections_router.py`, `test_spec_02_resolver.py` |
