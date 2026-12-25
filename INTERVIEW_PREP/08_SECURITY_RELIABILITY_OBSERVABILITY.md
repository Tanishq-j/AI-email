# 08 — Security, Reliability, and Observability

> **30-Second Summary:** Defense-in-depth across database (`FORCE RLS`, append-only `audit_log`), crypto (`MultiFernet`, HMAC webhooks/ack tokens), AI safety (`<<<UNTRUSTED_CONTENT>>>`, PII redaction, degraded-mode downgrade), and reliability (fail-closed Redis locks, at-most-once dispatch, `outcome_unknown` sweeper).

---

## 1. Risk & Control Matrix

| Risk | Where Handled in Code | Residual Risk | Improvement |
| :--- | :--- | :--- | :--- |
| **Cross-tenant data leak** | `database.py` (`maileo_app` + `app.current_org_id`), `migrations/007` (`FORCE RLS`), `routers/monitor.py` (`ISS-017` fixed) | System workers use `maileo_system` (`BYPASSRLS`) — must filter `org_id` carefully. | Add automated static check on `get_system_connection()` queries. |
| **Unauthenticated route** | `routes_policy.py` + `test_guard_route_policy_completeness` (80 OpenAPI paths audited) | None on tested paths after `ISS-017` fix. | Run OpenAPI auth matrix in CI on every PR. |
| **OAuth token theft / race** | `broker/encryption.py` (Fernet at rest), `token_broker.py` (`connection_lock` single-flight refresh) | `.env` keys on single VM disk. | Move to Azure Key Vault / GCP Secret Manager + Managed Identity. |
| **Duplicate email send** | `main.py` (`idempotency_key`), `actions.py` (`pending -> dispatched` before HTTP), `maintenance.py` (`outcome_unknown`) | User must manually resolve `outcome_unknown` if worker crashed mid-HTTP. | Query Gmail Sent folder by `X-Request-ID`/message metadata before retry. |
| **Prompt injection** | `nodes/classifier_agent.py` & `planner_agent.py` (`<<<UNTRUSTED_CONTENT>>>`), `redaction.py`, human approval gate | Model could still suggest a bad draft (blocked from auto-sending). | Add dedicated input/output content-safety classifier. |
| **Demo visitor abuse** | `demo_routes.py` (`demo_sessions` isolation), `executor.py` (raw MIME `To`/`Cc`/`Bcc` allowlist check) | `POST /demo/session` lacks per-IP rate limit (`ISS-020`) & 200KB cap (`ISS-025`). | Add IP rate limit and `max_length` validation on `SimulateInboundRequest`. |
| **Redis outage** | `broker/locks.py`, `state_store.py`, `ratelimit.py` fail closed; `queue/cache.py` fails open; AOF enabled | Single-node Redis in compose. | Managed Redis with HA replication for scale. |
| **Silent DB write loss** | `ai/gateway.py` (`logger.warning` added for `CI-3`) | `59` other `except Exception: pass` blocks identified in Phase 1.9. | Audit and add `logger.warning` to remaining silent catches. |
| **Webhook spoofing** | `context/routes.py` (Slack HMAC + 300s replay window; Jira SHA-256 token hash) | Slack skips check if `SLACK_SIGNING_SECRET` is empty (`ISS-011`). | Fail closed (`503`) when `APP_ENV=production` and secret is unset. |
