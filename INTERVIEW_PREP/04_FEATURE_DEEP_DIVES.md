# 04 — Feature Deep Dives & Worked End-to-End Trace

> **30-Second Summary:** Step-by-step data flows, design trade-offs, edge cases, and a complete worked trace of a realistic P0 outage email through every node of Maileo's pipeline.

---

## 1. Worked Example: Realistic Email Trace
**Input Email:**
> **From:** `priya.sre@acme-software.example`  
> **Subject:** `P0: Server down, customers can't log in — please create Jira ticket and alert on-call`  
> **Body:** `Auth-SSO pods are crash-looping in prod after deploy v2.4. Please open a Jira ticket in MAIL and alert on-call immediately.`

1. **Ingestion (`gmail_poller.py`):** `poll_gmail_connection` fetches message ID `msg_abc123`, inserts `(conn_id, 'msg_abc123', org_id, 'queued')` into `ingested_messages` (`ON CONFLICT DO NOTHING`), and enqueues `process_email.delay(conn_id, 'msg_abc123')` on `pipeline`.
2. **Identity Node (`identity_agent.py`):** Matches receiver in `load_user_registry()`, sets `classification = "Team"`, `user_info = {"identity_type": "Developer", ...}`.
3. **Classification Node (`classifier_agent.py`):** Wraps body in `<<<UNTRUSTED_CONTENT>>>`, calls `LLMClient` (`classify_v1.md`) → returns `ClassificationOutput`:
   ```json
   {"category": "Urgent_Fire", "urgency_score": 95, "short_summary": "Prod Auth-SSO outage blocking customer logins; needs Jira ticket & on-call alert."}
   ```
4. **Conditional Edge (`graph.py:should_research`):** Since `category == "Urgent_Fire"` (not `FYI_Read`/`Cold_Outreach`), routes to `researcher_node`.
5. **Researcher Node (`researcher_agent.py`):** Calls `retrieve_context(org_id, user_id, query, k=6)`. Embeds query via `BAAI/bge-small-en-v1.5` (384d), queries `context_chunks` under `app.current_org_id` RLS, boosts any chunk referencing Jira project/key by `+0.35`, decrypts `content_enc` in memory, and returns `context_status = "ok"`.
6. **Planner Node (`planner_agent.py`):** Wraps context in `<<<UNTRUSTED_RETRIEVED_CONTEXT>>>`, calls `LLMClient` (`plan_v1.md`) → returns `PlannerOutput` with `suggested_draft`, `reasoning`, and `command_package` (`action: "trigger_incident"`). If `degraded=True`, downgrades any auto-send to `archive_or_notify` + `pending`.
7. **Persistence & Alert (`ingestion/service.py` + `notifications/service.py`):** Writes `email_actions` + `draft_replies` (`status='Pending'`). For `Urgent_Fire`, `create_alert(level="critical")` bypasses quiet hours and triggers `webpush`/`telegram` at `0s`, `twilio_sms` at `120s`, `twilio_voice` at `300s` until acknowledged.
8. **Human Approval & Dispatch (`main.py` + `actions.py` + `executor.py`):** User clicks Approve (`POST /execute-draft/{id}`) → `HTTP 202` + `action_requests` (`pending`). `dispatch_action` flips status to `dispatched` *before* calling `DirectExecutor.execute` → `200 OK` → `succeeded`, `draft_replies.status = 'Executed'`.

---

## 2. Maileo vs. Rule-Based Automation vs. Single-Prompt LLM

| Dimension | Rule-Based (`if/else`) | Single-Prompt LLM Call | Maileo |
| :--- | :--- | :--- | :--- |
| **Unstructured text** | Breaks on paraphrasing | Handles well | Handles well (`classify_v1` + `plan_v1`) |
| **Skip wasted RAG/LLM** | N/A | Always pays full context cost | Conditional edge skips RAG on `FYI_Read`/`Cold_Outreach` |
| **LLM outage / bad JSON** | N/A | Crashes or hallucinates | Pydantic validation + multi-provider failover + `degraded=True` safety |
| **Duplicate sends on crash** | Possible | High risk | At-most-once `dispatched` state + `outcome_unknown` sweeper |
| **Multi-tenant isolation** | App-layer only | App-layer only | `FORCE ROW LEVEL SECURITY` + Fernet `content_enc` |

---

## 3. Feature Deep Dive: OAuth Token Broker (`broker/token_broker.py`)
- **Problem:** OAuth access tokens expire (Google: 1 hr; Atlassian: 1 hr with **rotating** refresh tokens). If two concurrent requests refresh Atlassian at once, the second invalidates the grant.
- **Solution:** `get_valid_access_token(conn_id, min_ttl=300)` checks expiry; if `< 300s` left, it acquires Redis `connection_lock(f"lock:conn:{conn_id}:refresh")`, re-reads the DB (double-checked locking), refreshes once, encrypts and stores the new tokens, and logs `'refreshed'` in `credential_provisioning_log`. On `400`/`401` (`invalid_grant`), it sets `status='needs_reconnect'` to stop retry storms.

## 4. Feature Deep Dive: Demo Mode Isolation (`demo_routes.py`)
- **Problem:** Let public visitors test Maileo without Google Sign-In and without spamming strangers.
- **Solution:** `POST /demo/session` creates a 32-char URL-safe `session_token` (`120` min TTL) in `demo_sessions` (with RLS). Inbound/draft/action rows are tagged with `demo_session_id`. Outbound calls in `DirectExecutor` decode raw MIME `To`/`Cc`/`Bcc` (Gmail), `attendees` (Calendar), `channel` (Slack), and `fields.project.key` (Jira) against `demo_outbound_allowlist` (60s Redis cache), redirecting any non-allowlisted target before any HTTP call.
