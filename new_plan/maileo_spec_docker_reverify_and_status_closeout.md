# MAILEO — SPEC: DOCKER RE-VERIFICATION, ISS-004 ROOT-CAUSE CHECK, AND REAL STATUS.MD CLOSEOUT

**Context:** This follows `REMEDIATION_AND_CLOSEOUT_REPORT.md`, which was reviewed and largely accepted — several items (A1, C3, C4, ISS-007/008/013/019/027) are genuinely verified with real evidence. This spec closes the remaining gaps: everything that was correctly marked "pending Docker Desktop," one unresolved root-cause question on ISS-004, the operator's decision on the two leftover test Gmail messages, and a demand for `STATUS.md`'s actual content (not a pointer to it).

**Before starting: confirm Docker Desktop is running** (`docker ps` succeeds) before attempting Part A. If it is still not available, say so plainly and stop — do not substitute a partial or simulated check for any item below.

---

## Part A — Docker-dependent re-verification (everything previously blocked)

### A1. Scratch Postgres 18 — from-scratch migration test, both passes
Using a fresh `maileo_scratch_pg18` (or equivalent) container, same approach as `phase_00.md` §0.9:
- **Pass 1 (fresh DB):** `init_db.create_tables`, then migrations `001` through `014` in order. Paste the full raw output. Every migration must report `OK` — this is the real proof that the `ISS-003` (`knowledge_base`) fix actually works, which code-level inspection alone doesn't confirm.
- **Pass 2 (idempotence — re-run the same migrations again on the already-migrated DB):** Paste the full raw output. Every migration must again report `OK`. This is the real proof that the `ISS-004` (`002_provisioned_workflows.sql`) fix works — but see Part B below before concluding this fix is correct, not just passing.

Do not mark `ISS-003` or `ISS-004` as fully Verified until both passes are clean **and** Part B's question is answered.

### A2. `ISS-011` — Slack HMAC fail-closed, live re-test
Re-run (or write, if it doesn't already exist) a test proving:
- With `SLACK_SIGNING_SECRET` unset and `APP_ENV=production`: the webhook endpoint returns `503`.
- With `SLACK_SIGNING_SECRET` set: valid signature → `200`, invalid signature → `401`, as before.
Paste the real test run output (not a description of what it should do).

### A3. `demo_sessions` / `demo_outbound_allowlist` cross-tenant RLS test — on local `db-1`
Since Neon's `neondb_owner` can't `SET ROLE maileo_app` (confirmed: `rolbypassrls=True`), this specific test has to run against local `db-1`, which should already have migration `014` applied (confirm it does; apply it first if not).
- As `maileo_app` with `app.current_org_id` set to org B, attempt `SELECT`/`UPDATE`/`DELETE` against org A's rows in `demo_sessions`, and attempt an `INSERT` with a mismatched `organization_id`.
- Paste the raw result in the same `SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True` style as `phase_02.md` §2.1–2.2.
- Also confirm `demo_outbound_allowlist`'s `demo_allowlist_read` policy (`FOR SELECT USING (true)`) behaves as intended — since it's a read-for-all policy, confirm this is actually the correct intent (it's a shared allowlist, not per-tenant data) rather than an oversight, and say so explicitly in your report.

### A4. `ISS-002` — dev Postgres image upgrade, startup check
Bring up the dev stack with the updated `pgvector/pgvector:pg18` image in `docker-compose.yml`. Confirm `docker compose up` succeeds and `/health/ready` returns `200`. Paste the raw output.

### A5. `ISS-006` — dependency pinning
Run `pip freeze` inside the actual running backend container (not the host) and use that output to pin all 22 packages in `backend/requirements.txt` to exact versions. Rebuild the backend image and confirm it still starts and the full test suite still passes.

### A6. `ISS-012` / static analysis tools — install and run
Install `ruff`, `mypy`, `bandit`, `vulture`, `pip-audit` into a dedicated dev/audit virtual environment (not the production image). Run all five once against the current codebase and paste a summary of what each reports. You do not need to fix what they flag in this pass — just get them running with real output, establishing a baseline.

### A7. `ISS-014` — retry `npm audit`
The previous attempt failed on a network error unrelated to Docker. Retry `npm audit --omit=dev` and paste the real result. If a patched `axios` is available outside the `1.0.0–1.19.0` range and compatible with the current dependency tree, upgrade and confirm the frontend still builds; if not, say so.

### A8. Container test re-runs — `ISS-016`, `ISS-018`, `ISS-020`, `ISS-025`
These were fixed in code but not yet re-tested in a running container. For each, run (or write, if missing) the test that proves the fix, and paste the real output:
- `ISS-016`: a malformed (non-UUID) `alert_id` to `acknowledge_alert` now returns `422`/`404`, not `500`.
- `ISS-018`: `DELETE /drafts/{draft_id}` on a nonexistent/foreign-org draft now returns `404`, not `200`.
- `ISS-020`: 15 consecutive `POST /demo/session` calls from one IP now hit a rate limit (expect `429` or equivalent after the configured threshold) instead of all returning `200`.
- `ISS-025`: an oversized (>50,000 char) payload to `POST /demo/{token}/simulate-inbound` now returns `413`.

---

## Part B — ISS-004 root-cause question (answer before closing this issue)

The report states that `003_connections_and_actions.sql` drops and recreates `provisioned_workflows` **without** an `action_type` column at all, which is why re-running `002`'s index creation fails on a fresh idempotence pass. The fix applied — skip the index if the column doesn't exist — makes the migration *pass*, but doesn't establish whether that's actually correct behavior.

**Answer directly:** Is `provisioned_workflows.action_type` supposed to exist on the table as currently used by the live application code (check anywhere `provisioned_workflows` is queried or written to, in both the retained live code and anything referencing it historically)? Two possible outcomes, and say which one is true:
- **(a)** `action_type` is genuinely unused/dead now (e.g. a leftover from pre-n8n-removal design) and `003`'s omission of it is correct — in which case the `002` fix (skip the index gracefully) is the right permanent fix, not just a workaround.
- **(b)** `action_type` is still needed somewhere and `003` dropping it is itself a real bug — in which case `003` needs fixing to preserve or recreate the column, and `002`'s index should actually be created, not skipped.

Do not just restate that the fix makes the migration pass — that was already known. Answer which of (a) or (b) is true, with the grep/evidence that shows it.

---

## Part C — External Gmail test objects (operator decision)

`external_objects_ledger.md` lists two real Gmail messages sent to the dedicated demo account during Phase 4 live testing:
- `1a25b0e475dc0a43`
- `1a25b0f5ba0f250c`

**OPERATOR DECISION:** 
- Delete both messages via the Gmail API (trash or permanent delete — specify which you want). Confirm each deletion with the real API response, then update `external_objects_ledger.md` accordingly.


---

## Part D — STATUS.md: paste the real content, not a pointer

The previous report said the rebuilt `STATUS.md` is "saved... not duplicated here to avoid drift — read directly." This project's standing rule, established after three earlier incidents of exactly this kind of claim turning out to be stale or wrong, is: **"STATUS.md was updated" is never accepted without the actual pasted text.** A file path is not evidence.

Paste the full, current, verbatim content of `docs/verification/STATUS.md` in your report for this spec. If it has not changed since the last report, paste it anyway so it can be reviewed directly — don't assume it was already seen.

---

## Part E — Final wrap-up, only after A–D are complete

Once every item above has real evidence (not "pending," not "fixed in code" without a container re-test, not a pointer to a file):
- Run the full backend test suite one more time (`pytest --tb=short -q`) and the frontend build one more time, and paste both raw results, to confirm nothing in this pass broke anything previously passing.
- Give a short, honest summary of anything from this entire audit-and-remediation arc that is still open, deferred, or not fully closed — don't let anything quietly fall off the list. If everything above closes cleanly, say so plainly; if something doesn't, say that plainly too.

---

## What's still explicitly out of scope

- The git-history scrub for the old Groq key (proposed, not executed) stays optional and operator-gated — do not run it as part of this spec.
- Telegram/Twilio live tests, the 30-minute Celery soak test, and `tc` packet-loss/disk-pressure fault injection remain deferred, same as before.
