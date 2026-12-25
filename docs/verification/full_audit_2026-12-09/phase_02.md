# Phase 2 — Data Layer, Tenancy, RLS, Encryption, Retention

**Date:** 2026-12-09  
**Status:** Done (note: 2.7 live multi-provider marker sweep executes in Phases 4–6 & 14.1)

---

## 2.1 – 2.2 Schema & Live Cross-Tenant RLS Matrix
- Applied missing `011_demo_mode_and_llm_gateway.sql` and `012_demo_impl_detail.sql` to local `db-1`.
- Found `demo_sessions` lacked `ENABLE/FORCE ROW LEVEL SECURITY` and `GRANT SELECT, INSERT, UPDATE, DELETE` for `maileo_app, maileo_system` in `011`/`012` (`ISS-015`); applied on `db-1` to match Neon.
- Live cross-tenant RLS test as `maileo_app` (`app.current_org_id = org_b`, targeting `org_a` rows):
```text
  email_actions          | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  draft_replies          | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  action_requests        | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  demo_sessions          | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  platform_connections   | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  ingested_messages      | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  context_chunks         | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  llm_usage              | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
```

## 2.3 Privileged Paths (`maileo_app`)
```text
  signup_requests: DENIED (InsufficientPrivilege: permission denied for table signup_requests)
  refresh_tokens: DENIED (InsufficientPrivilege: permission denied for table refresh_tokens)
  system_settings: DENIED (InsufficientPrivilege: permission denied for table system_settings)
  task_failures: DENIED (InsufficientPrivilege: permission denied for table task_failures)
```

## 2.4 Tenant Deletion Completeness
- `REGISTERED_TENANT_DELETERS` covers `29` tables in child-before-parent order (all `organization_id` tables except intentionally append-only `audit_log`).
- Deleted `4` audit orgs cleanly with `0` foreign key errors and `0` leftover rows.

## 2.6 Encryption at Rest
```text
2.6 ENCRYPTION: type=bytes prefix=b'gAAAAABrGVB1' len=120 roundtrip_ok=True wrong_key_rejected=True
```

## 2.8 Audit Log Append-Only
```text
2.8 AUDIT_LOG DELETE: DENIED -> audit_log is append-only; UPDATE and DELETE are prohibited
```

## 2.9 Neon Behavior & Latency
```text
2.9 NEON: version=PostgreSQL 18.7 (1a43115) on a... orgs=102 connect_and_query_ms=2064
```

## 2.10 Backup/Restore From App's Perspective
- Ran `test_spec_05_hardening.py` against `scratch_restore` (`maileo_scratch_pg18`):
```text
18 passed, 3 warnings in 13.48s
```
