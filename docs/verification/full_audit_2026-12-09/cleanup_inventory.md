# Phase 18.A — Cleanup Inventory (Read-Only)

**Date:** 2026-12-09  
**Branch:** `audit/full-2026-12-09` (backup `C:\Users\123ta\maileo_backups\neon_pre_audit_2026-12-09.sql` verified restorable in Phase 0.2)

---

## Class 1 — Safe, Untracked or Regenerable Artifacts
- Untracked `*.log` (`requests.log`, `backend/requests.log`) and local `__pycache__` / `.pytest_cache` (now ignored by `.gitignore` commit `1392ad7`).
- Temporary Docker container `maileo_scratch_pg18` (used for Phase 0.2/0.9/2.10) — can be removed via `docker rm -f maileo_scratch_pg18`.
- **Risk:** Low. **Rollback:** Regenerated automatically on run.

## Class 2 — Tracked / Present but Unused or Superseded (Needs Operator Approval)
1. `frontend/src/components/CommandCenter.jsx`: `0` external references across `frontend/src/` (Phase 12.1). **Risk:** Low. **Rollback:** `git checkout`.
2. `backend/app/idempotency.py`: Queries non-existent `idempotency_records` table (`ISS-024`, Phase 8.1 R10); `action_requests` has its own `(organization_id, idempotency_key)` unique index. Check callers before removal. **Risk:** Low-Medium. **Rollback:** `git checkout`.
3. `backend/app/seed_dashboard.py`: Hardcodes `localhost:5432` (`ISS-008`); one-off dev seeder. **Risk:** Low. **Rollback:** `git checkout`.
4. Legacy Demo Subsystem (`demo_items` table, `llm_call_log` table from migration `011`, and any unmounted legacy `/api/v1/demo/*` handlers in `demo_routes.py`): Superseded by `demo_sessions` + `ingested_messages` + `action_requests` + `llm_usage`. **Risk:** Medium. **Rollback:** `git checkout` / reverse migration.

## Class 3 — Database Objects Apparently Unused
- `demo_items` (2 rows) and `llm_call_log` (13 rows) in Neon & `db-1` (superseded by `012_demo_impl_detail.sql`). Removal requires a reviewed migration applied to scratch first, then Neon with explicit operator approval.

## Class 4 — Never Delete Without a Separate Explicit Decision
- All `backend/migrations/*`
- `docs/verification/*`, `docs/reports/*`, `docs/AGENT_RULES.md`, `new_plan/*`
- `.env`, `deploy/.env.prod`, `THIRD_PARTY_LICENSES`
- **`N8nExecutor` (`backend/app/n8n/`, `EXECUTOR_BACKEND`, `provisioned_workflows`)** — **CI-8 / Decision E3 open:** Question for operator: keep through one stable release per Spec 07 E3, or schedule removal?

## Class 5 — Dependencies
- `backend/requirements.txt` (`22` unpinned packages, `ISS-006`) — pinning recommended rather than removal until `deptry` is run.
