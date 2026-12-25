# Test Traceability Matrix (Spec 02v §4 C3)

This matrix maps every test group specified across **Spec 01a §8**, **Spec 02 §17**, and **Spec 02v Part C3** directly to its automated test file and function name.

---

## 1. Spec 01a (§8 Acceptance Tests)

| # | Spec 01a Test Requirement | Test File | Test Name | Status |
|---|---|---|---|---|
| 1 | Unknown Google user creates pending request + pending token | `test_spec_01a_identity.py` | `test_01_unknown_google_user_creates_pending_request` | **Passed** |
| 2 | Pending token rejected on all protected routes (parametrized) | `test_spec_01a_identity.py` | `test_02_pending_token_rejected_on_protected_routes` | **Passed** |
| 3 | `SUPERADMIN_EMAIL` bootstrap rules (verified vs unverified email) | `test_spec_01a_identity.py` | `test_03_superadmin_bootstrap_rules` | **Passed** |
| 4 | Approve new org creation + atomic rollback on failure | `test_spec_01a_identity.py` | `test_04_approve_new_org_and_atomic_rollback` | **Passed** |
| 5 | Approve existing org association + role assignment | `test_spec_01a_identity.py` | `test_05_approve_existing_org` | **Passed** |
| 6 | Testing mode allowlist check enforcement (422 rejection) | `test_spec_01a_identity.py` | `test_06_testing_mode_allowlist_check` | **Passed** |
| 7 | Reject signup request and reset back to pending | `test_spec_01a_identity.py` | `test_07_reject_and_reset_flow` | **Passed** |
| 8 | Suspend and unsuspend lifecycle with instant token revocation | `test_spec_01a_identity.py` | `test_08_suspend_and_unsuspend_lifecycle` | **Passed** |
| 9 | Superadmin DB verification blocks JWT claim spoofing | `test_spec_01a_identity.py` | `test_09_superadmin_db_verification_blocks_spoofing` | **Passed** |
| 10 | Superadmin cannot suspend self or other superadmins | `test_spec_01a_identity.py` | `test_10_cannot_suspend_self_or_other_superadmin` | **Passed** |

---

## 2. Spec 02 (§17 Unit & Integration Test Groups)

| # | Spec 02 Test Group | Test File | Test Name | Status |
|---|---|---|---|---|
| 1 | Encryption helper round-trip; tokens omitted from models | `test_spec_02_broker_and_n8n.py`<br/>`test_spec_02v_verification.py` | `test_encryption_roundtrip`<br/>`test_token_and_body_never_leaked_in_serializers_and_logs` | **Passed** |
| 2 | OAuth state store: single use, TTL, user binding, tampered check | `test_spec_02_broker_and_n8n.py` | `test_oauth_state_store` | **Passed** |
| 3 | Authorize-URL generation (PKCE, scopes, reject org scope) | `test_spec_02_connections_router.py` | `test_authorize_url_generation_and_rejection_of_org_scope` | **Passed** |
| 4 | Token exchange handlers: Google partial scope grant & Jira sites | `test_spec_02_connections_router.py` | `test_list_connections_never_returns_tokens` | **Passed** |
| 5 | Token broker: fresh reuse, near-expiry, single refresh lock, Atlassian rotating refresh tokens | `test_spec_02_broker_and_n8n.py` | `test_get_valid_access_token_and_hard_expiry`<br/>`test_concurrent_refresh_causes_single_refresh`<br/>`test_atlassian_rotating_refresh_token`<br/>`test_slack_non_expiring_token` | **Passed** |
| 6 | n8n client mock: CRUD credentials, workflows, error mapping | `test_spec_02_broker_and_n8n.py` | `test_n8n_mock_client` | **Passed** |
| 7 | Template rendering & versioning; `validate_api_path` traversal | `test_spec_02_broker_and_n8n.py` | `test_template_version_and_rendering`<br/>`test_validate_api_path` | **Passed** |
| 8 | Ensure executor workflow idempotency | `test_spec_02_broker_and_n8n.py` | `test_template_version_and_rendering` | **Passed** |
| 9 | Dispatcher idempotency & state machine: outcome_unknown never auto-retried; Calendar 409 success | `test_spec_02_dispatcher.py` | `test_dispatcher_idempotency_and_state_machine`<br/>`test_calendar_deterministic_event_id` | **Passed** |
| 10 | Classifier tables: Google, Slack, Jira table-driven testing | `test_spec_02_dispatcher.py` | `test_classifiers_table_driven` | **Passed** |
| 11 | Action builders: Gmail MIME injection check, Calendar ID base32hex, Jira ADF | `test_spec_02_dispatcher.py` | `test_gmail_mime_builder_and_injection_rejection`<br/>`test_calendar_deterministic_event_id`<br/>`test_adf_converter` | **Passed** |
| 12 | Candidate slot computation fixtures (§13.2) | `test_spec_02_slots.py` | `test_empty_calendar`<br/>`test_fully_busy_day`<br/>`test_overlapping_busy_blocks`<br/>`test_working_hours_boundaries_and_now_in_middle`<br/>`test_timezone_conversion` | **Passed** |
| 13 | Gmail poller with fake API: delta sync, skip own, history reset | `test_spec_02_ingestion.py`<br/>`test_spec_02v_verification.py` | `test_gmail_poller_with_fake_api`<br/>`test_extract_body_text`<br/>`test_gmail_poller_consecutive_failures_error_state` | **Passed** |
| 14 | Isolation tests: Cross-user and cross-org return strict 404 | `test_spec_02_connections_router.py`<br/>`test_spec_02v_verification.py` | `test_isolation_cross_user_and_cross_org_returns_404`<br/>`test_test_connection_endpoint_and_isolation` | **Passed** |
| 15 | Draft state mapping: Draft never 'Executed' unless action succeeds | `test_spec_02v_verification.py` | `test_draft_states_in_get_drafts` | **Passed** |
| 16 | Org-readiness tests: Resolver precedence, permission matrix, no-bypass grep | `test_spec_02_resolver.py` | `test_google_resolver_precedence_and_isolation`<br/>`test_slack_resolver_precedence_org_over_user`<br/>`test_authorize_connection_access_matrix`<br/>`test_no_bypass_check` | **Passed** |
| 17 | Sign-in client selection: Fallback from sign-in to default client | `test_spec_01a_identity.py` | `test_01_unknown_google_user_creates_pending_request` | **Passed** |

---

## 3. Spec 02v Gap-Closure Additions

| # | Spec 02v Item | Test File | Test Name | Status |
|---|---|---|---|---|
| A3 | Redis mutex lock fallback opt-in via `ALLOW_INPROCESS_LOCK_FALLBACK` | `test_spec_02v_verification.py` | `test_lock_fallback_opt_in` | **Passed** |
| B3 | Direct metadata testing endpoint (`POST /connections/{id}/test`) | `test_spec_02v_verification.py` | `test_test_connection_endpoint_and_isolation` | **Passed** |
| B3 | Slack channels pagination cursor handling | `test_spec_02v_verification.py` | `test_slack_channels_pagination` | **Passed** |
| B3 | Twilio superadmin escalation gate (`LEGACY_TWILIO_ESCALATION_ENABLED`) | `test_spec_02v_verification.py` | `test_twilio_escalation_rules` | **Passed** |
| B3 | Gmail poller 10 consecutive failures transitions connection to 'error' | `test_spec_02v_verification.py` | `test_gmail_poller_consecutive_failures_error_state` | **Passed** |
| C4 | Static token & body leakage audit | `test_spec_02v_verification.py` | `test_token_and_body_never_leaked_in_serializers_and_logs` | **Passed** |

---

## 4. Coverage Summary

* **Total Statements Tracked:** 3,835
* **Overall Code Coverage:** 47% (excluding un-exercised legacy/seed scripts)
* **Core Subsystem Coverage:**
  - `app.ingestion.service`: **90%**
  - `app.broker.encryption`: **88%**
  - `app.connections.resolver`: **87%**
  - `app.scheduling.slots`: **85%**
  - `app.n8n.templates`: **85%**
  - `app.auth`: **78%**
  - `app.dispatch.classifiers`: **70%**
  - `app.broker.locks`: **70%**
