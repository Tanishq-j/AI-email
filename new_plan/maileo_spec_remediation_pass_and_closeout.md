# MAILEO — SPEC: REMEDIATION PASS AND POST-AUDIT CLOSEOUT

**Context:** This follows the full 19-phase audit (`FINAL_REPORT.md` + raw evidence in `phase_00.md`–`phase_19.md`, `issues_register.md`, `fix_register.md`, `cleanup_inventory.md`, `external_objects_ledger.md`), which has been independently reviewed phase-by-phase against the raw evidence and accepted as credible. Three operator decisions are now final and should be treated as settled, not re-opened:

1. **CI-8 / N8nExecutor deletion:** The operator explicitly approved removing all 4 cleanup classes (including `N8nExecutor`, `backend/app/n8n/`, `EXECUTOR_BACKEND`-related code paths) on `2026-12-16T16:45:06+05:30`, overriding the earlier "wait for one stable release" hold. **CI-8 is now closed.** Do not re-introduce n8n code or re-litigate this decision.
2. **STOP G / Gemini paid-terms gate:** The operator has decided to **leave Gemini on its current free-tier/unconfirmed status permanently.** `GEMINI_PAID_TERMS_CONFIRMED` should remain unset/false — this is the intended, final state, not a pending item. **STOP G is now closed by decision**, not by configuration change. Do not prompt the operator again about accepting Gemini's paid terms unless they raise it themselves.
3. **ISS-005 (leaked Groq key):** The operator has rotated the Groq API key. The **old** key found in commit `b77df04f3bf3` is now invalid, which substantially reduces the real-world risk — but the key string itself is still reachable in git history on `main`/`origin/main`. Scrubbing it is addressed in Part A below as a recommended-but-not-blocking cleanup.

Everything in this spec should be read with the project's standing discipline in full force: **no "Fixed" or "Verified" claim is accepted without the actual raw command output, diff, or query result pasted back** — a narrative description is not evidence. Do not mark any item below as done without the evidence the item itself asks for.

---

## Part A — Security follow-up (not blocking, but recommended)

### A1. Confirm the rotated key is no longer valid
Make one real API call to Groq using the **old** key value (the one recovered from `b77df04f3bf3`, read directly from git history — do not use `.env`) and confirm it returns an authentication failure (401/403). Paste the raw response. This closes the loop on "rotation" actually having taken effect, rather than just reflecting a changed `.env` value that was never tested against the live API.

### A2. Git history scrub (optional, operator's call)
This is **not required** before anything else in this spec proceeds, since the exposed key is now invalid. If the operator later decides to make this repository public, or wants to tidy git history regardless:
- Identify every commit/branch where the key string appears (not just `b77df04f3bf3` — check if it was re-committed anywhere since).
- Propose (don't execute) either `git filter-repo` or BFG Repo-Cleaner as the mechanism, and note that this rewrites history and requires force-pushing + all collaborators re-cloning.
- Flag this explicitly as something to only do with the operator's direct go-ahead given the disruption it causes — do not run it as part of this spec.

---

## Part B — Migration integrity (ISS-003, ISS-004)

The from-scratch migration test in `phase_00.md` §0.9 showed real failures on both the first pass and the idempotence re-run pass. These need fixing and **re-proving**, not just patching.

### B1. Fix ISS-003 — `knowledge_base` does not exist on a fresh database
`backend/migrations/001_multi_tenancy_foundation.sql` and `007_hardening_security_and_rls.sql` both assume `knowledge_base` already exists (they `ALTER`/`UPDATE`/index/RLS-enable it), but neither `init_db.py` nor any earlier migration actually creates it.
- Add `CREATE TABLE IF NOT EXISTS knowledge_base (...)` with the correct schema (infer the correct columns from how `001` and `007` reference it, and from the live schema on Neon/`db-1`, since those databases already have a working `knowledge_base` table — diff against that as the source of truth) to `init_db.py`, or create the table at the very top of `001` before it's altered. Choose whichever location is more consistent with how the rest of `init_db.py`/`001` are structured, and say which you picked and why.

### B2. Fix ISS-004 — `002_provisioned_workflows.sql` is not idempotent
Guard every `ALTER`/`CREATE INDEX` statement in this file with `IF NOT EXISTS` or an explicit column-existence check, consistent with how idempotence is already handled elsewhere in the migration set.

### B3. Re-run the from-scratch migration test, twice
Using a fresh scratch Postgres 18 container (same approach as `phase_00.md` §0.9, `maileo_scratch_pg18` or equivalent):
- **Pass 1 (fresh DB):** `init_db.create_tables` then migrations `001` through `013` in order. Paste the full raw output. Every migration must report `OK`.
- **Pass 2 (idempotence — re-run the exact same migrations again on the now-migrated DB):** Paste the full raw output. Every migration must again report `OK` (not fail on "already exists" type errors).

Do not mark ISS-003/ISS-004 as Fixed unless both passes are clean.

---

## Part C — Security hardening (ISS-011, ISS-015) and remote Neon reconciliation

### C1. Fix ISS-011 — Slack HMAC signature verification fails open
In `backend/app/context/routes.py` (around lines 454–463), the current behavior is: if `SLACK_SIGNING_SECRET` is empty/unset, HMAC verification is skipped entirely and only the 5-minute timestamp check runs — **regardless of environment**, meaning this is also a live production risk, not just a local-dev convenience.
- Change the behavior so that when `SLACK_SIGNING_SECRET` is unset:
  - If `APP_ENV` (or equivalent env var — confirm the actual name used in this codebase) is `production`, **fail closed**: return `503` (service misconfigured) rather than accepting the request.
  - In any other environment (local/test), allow an explicit, clearly-named bypass (e.g. only when a test fixture sets a flag), not a silent default.
- Add or update a test that proves: (a) with `SLACK_SIGNING_SECRET` unset and `APP_ENV=production`, the endpoint returns `503`; (b) with it set, valid/invalid signatures behave as they do today (`200`/`401`). Paste the real test run output.

### C2. Fix ISS-015 — RLS/grants missing from the migration files themselves
`011_demo_mode_and_llm_gateway.sql` and `012_demo_impl_detail.sql` create `demo_sessions`, `demo_items` (now dropped), `llm_call_log` (now dropped), and `demo_outbound_allowlist` with no `ENABLE/FORCE ROW LEVEL SECURITY`, no RLS policies, and no `GRANT`s for `maileo_app`/`maileo_system`. These were applied manually and outside the SQL files on Neon for `demo_sessions` only — `demo_outbound_allowlist` currently has `rowsecurity = False` on Neon right now.
- Create `backend/migrations/014_demo_rls_and_grants.sql` that adds the exact `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, RLS policy definitions, and `GRANT SELECT, INSERT, UPDATE, DELETE` statements for both `demo_sessions` and `demo_outbound_allowlist`, matching the pattern used for every other tenant-scoped table in `005_hardening_security_and_rls.sql`/`007_hardening_security_and_rls.sql`.
- Apply this migration to **both** local `db-1` and remote Neon.
- Re-run the live cross-tenant RLS matrix test (same style as `phase_02.md` §2.1–2.2) specifically against `demo_sessions` and `demo_outbound_allowlist` on Neon, and paste the raw `SELECT=/UPDATE=/DELETE=/INSERT_WRONG_ORG_DENIED=` style output.
- Confirm via a direct query that `demo_outbound_allowlist.rowsecurity` is now `True` on Neon. Paste the query and its result.

### C3. Apply migration `013` to remote Neon
`013_cleanup_unused_demo_tables.sql` (dropping `demo_items` and `llm_call_log`) was approved by the operator as part of the Phase 18 cleanup but was only ever applied locally. Since the cleanup was approved, finish it:
- Take a fresh Neon backup first (same `pg_dump` approach as `phase_00.md` §0.2), confirm it completed, and note the backup file path/size.
- Apply migration `013` to remote Neon.
- Confirm via a direct query that `demo_items` and `llm_call_log` no longer exist on Neon. Paste the query and its result.

### C4. Full migration reconciliation check
Beyond migration `013`, confirm there is no other migration applied locally but not on Neon. Since there is no `schema_migrations` tracking table, do this by comparing table/column existence directly (same style as `phase_19.md`'s earlier `NEON_012_COLS` check) for every migration `001`–`014`. Paste the comparison output. If a tracking mechanism would make this easier going forward, you may propose adding a simple `schema_migrations` table — but don't add one unilaterally without flagging it as a proposal first.

---

## Part D — Lower-priority batch (fix all of these; none are individually blocking, but address all together in one pass)

For each item, paste the real evidence the item asks for — a fix with no re-test is not accepted.

- **ISS-002 (partial):** Finish upgrading the local dev Postgres image from `ankane/pgvector:v0.5.1` (PG 15.4) to `pgvector/pgvector:pg18` to match Neon's actual version, and confirm the dev stack still comes up healthy afterward (`docker compose up`, `/health/ready` → `200`).
- **ISS-006:** Pin all 22 packages in `backend/requirements.txt` to the exact versions currently installed/tested (`pip freeze` against the working container), and confirm the backend still builds and the full test suite still passes afterward.
- **ISS-007 / ISS-008:** Replace every hardcoded `http://127.0.0.1:8000` in the 6 affected frontend components with `import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"`, and replace the hardcoded `postgresql://user:password@localhost:5432/email_intelligence` DSN in `backend/app/routers/monitor.py:24` and `backend/app/seed_dashboard.py:6` with `os.getenv("DATABASE_URL") or ...`. Confirm the frontend still builds and the backend still starts.
- **ISS-012 / ISS-013:** Install `ruff`, `mypy`, `bandit`, `vulture`, `pip-audit` into a dedicated dev/audit virtual environment (not the production container), and add `frontend/eslint.config.js` so `npm run lint` runs. Run all of them once and paste a summary of what each tool reports — you don't need to fix everything they flag in this pass, just get them running and show their actual output so future passes have a real baseline.
- **ISS-014:** Check whether a patched `axios` release (outside the `1.0.0–1.19.0` vulnerable range) is available and compatible with the current frontend dependency tree; if so, upgrade and confirm `npm audit --omit=dev` no longer flags it and the frontend still builds. If not yet available, say so plainly rather than forcing an upgrade that breaks something else.
- **ISS-016:** Validate `alert_id` as a UUID (or type-annotate it as `UUID` in the route signature) in `acknowledge_alert` so a malformed ID returns `422`/`404` instead of a raw `500`.
- **ISS-018:** Change `DELETE /drafts/{draft_id}` to return `404` instead of `200` when `cursor.rowcount == 0` (i.e. the row wasn't found for this org), rather than returning success and logging a spurious audit row.
- **ISS-019:** Decide and apply a fix for `audit_log.organization_id`'s `ON DELETE SET NULL` FK triggering `prevent_audit_log_modification()` during org deletion — either drop the FK constraint or change the column to an un-FK'd UUID, whichever is more consistent with `audit_log`'s append-only design. State which you chose and why, and confirm org deletion (the same style of test as `phase_02.md` §2.4) still completes cleanly afterward.
- **ISS-020:** Add an IP-based rate limit to `POST /demo/session`, consistent with the existing `ratelimit.py` fail-closed pattern used elsewhere. Re-run the same 15-consecutive-call test from `phase_03.md` §3.5 and confirm it now returns `429` (or equivalent) after the limit is hit.
- **ISS-025:** Add a payload size cap to `POST /demo/{token}/simulate-inbound` (the `big_200k` test currently returns `200` with no cap). Pick a reasonable limit (e.g. the same cap used elsewhere for inbound content, if one exists) and confirm an oversized payload now returns `413`.
- **ISS-027:** Update `.env.example` to include the `42+` currently-missing variables identified in `phase_17.md` §17.2 (`DEMO_*`, `GEMINI_*`, `OPENROUTER_*`, `VAPID_*`, `TELEGRAM_*`, `TWILIO_*`, retention-days vars, etc.), with placeholder/example values, not real ones.

---

## Part E — Outstanding external objects (needs operator decision — ask, don't assume)

`external_objects_ledger.md` lists two real Gmail messages sent to the demo account during live Phase 4 testing (`1a25b0e475dc0a43` and `1a25b0f5ba0f250c`) still marked **"Pending (Phase 18.D)"** — a Phase 18.D external-object cleanup step was referenced but never actually performed in Phase 18 as reported.

**Do not delete or modify these without operator confirmation.** Present the operator with the choice: (a) leave them in the demo account's Sent/Inbox as-is (low stakes, since it's a dedicated throwaway test account), or (b) delete/trash them via the Gmail API for tidiness. Record whichever answer comes back and act on it, then update `external_objects_ledger.md`'s "Deleted?" column accordingly.

---

## Part F — Docs/STATUS.md reconciliation

Once Parts A–E are complete (or explicitly deferred with a stated reason), do a final `STATUS.md` update — a real rewrite reflecting the actual current state, not an append — covering:
- CI-8 marked **Closed** (operator-approved full n8n removal, 2026-12-16).
- STOP G marked **Closed by operator decision** (Gemini remains free-tier permanently; this is not a pending item).
- ISS-005 marked **Mitigated** (key rotated; git-history scrub tracked separately as optional/operator's-call, not blocking).
- The full post-cleanup architecture state (no n8n anywhere in the live code path, `EXECUTOR_BACKEND=direct` as the only executor, migration `014` and the now-applied migration `013` on Neon).
- Any Part D items that end up deferred, with a one-line reason each.

Paste the real, full content of the rebuilt `STATUS.md` in your report — per this project's standing rule, "STATUS.md was updated" is never accepted without seeing its actual text.

---

## What's explicitly out of scope for this spec

- The 30-minute Celery soak test, `tc` packet-loss/disk-pressure fault injection, Telegram/Twilio live tests, and a clean-checkout reproducibility test remain deferred (per `FINAL_REPORT.md`'s "Never Run" list) and are not part of this pass — they stay tracked as open items for whenever Telegram/Twilio credentials and scheduling allow.
- Do not attempt the git-history scrub (Part A2) without the operator's explicit go-ahead.
- Do not touch the two pending external Gmail objects (Part E) without the operator's explicit answer.
