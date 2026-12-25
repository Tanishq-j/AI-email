# MAILEO — SPEC: FINAL BUG FIXES AND AUDIT-ARC CLOSEOUT

**Context:** This is intended to be the last spec in the full-audit-and-remediation arc that started with `maileo_spec_full_project_test_and_cleanup.md`. Everything else from that arc is in good shape with real evidence behind it. This spec exists to close the handful of genuinely remaining items so the project can move to planning its next phase of work with a clean baseline.

Standing rule still applies throughout: no "Fixed"/"Verified" claim without the actual raw command output, diff, or test result pasted back.

---

## Part A — Fix the two real stale-reference bugs (and sweep for any more like them)

The previous static-analysis pass (A6) found two live `NameError` risks left over from the n8n removal, in files that weren't directly touched by that removal work:
1. `backend/app/dispatch/dispatcher.py:343` — references `ensure_n8n_credential_synced`, which no longer exists.
2. `backend/app/queue/tasks/context_tasks.py:171,191` — uses `uuid` without importing it.

### A1. Fix both
- In `dispatcher.py:343`: remove the call entirely (and whatever branch/condition leads into it) if it's genuinely dead code from the old n8n credential-sync path, or replace it with the correct current equivalent if something still needs to happen there. State which you did and why.
- In `context_tasks.py`: add the missing `import uuid` (or `from uuid import ...`, matching whatever style the rest of the file uses).

### A2. Sweep for more of the same
The previous `mypy` run only covered `backend/app/dispatch`, `backend/app/ai`, `backend/app/queue`, and `backend/app/broker` — not the whole backend. Before considering this class of bug closed:
- Run `mypy backend/app --ignore-missing-imports` across the **entire** backend app directory (not just those four subfolders) and paste the full output.
- Separately, grep the entire `backend/app/` tree for any other reference to removed n8n-era symbols (`N8nExecutor`, `N8nClient`, `ensure_n8n_credential_synced`, or anything else that was deleted in Phase 18 Class 4) to catch anything `mypy` might not flag (e.g. inside a string, a comment describing intended-but-dead behavior, or a type-annotation-only usage). Paste the grep output.
- Fix anything else this turns up, the same way as A1.

### A3. Re-verify
- Re-run the full backend test suite (`pytest --tb=short -q`) and confirm no regressions.
- If there's any existing test that exercises the `dispatcher.py` code path around line 343, confirm it still passes; if there isn't one, you don't need to add one specifically for this fix unless it's trivial to do — a clean `mypy`/grep sweep plus the full suite passing is sufficient evidence here.

---

## Part B — `react-router` vulnerability: assess, then act

`npm audit --omit=dev` still flags `react-router` (among others) after the `axios` upgrade. Unlike `vite` (a build-time tool with no browser runtime exposure), `react-router` does run in the browser, so this needs an actual judgment call, not just a line in a table.

### B1. Get the specifics
Run `npm audit --omit=dev` again and paste the full, current output for the remaining vulnerabilities — not just a count. For each one affecting `react-router` specifically, note: the CVE/advisory ID, the severity, and what the vulnerable code path actually does (e.g. does it require a specific usage pattern this app doesn't have, or is it exploitable as used here).

### B2. Decide and act
- If a patched `react-router` version exists that's compatible with the current frontend dependency tree (check against whatever major version is in use — this may be a breaking upgrade), upgrade to it, confirm `npm run build` still succeeds, do a quick smoke pass on the main routes (homepage, `/demo`, `/login`, at minimum) the same way Phase 12's browser QA did, and confirm `npm audit` no longer flags it.
- If no non-breaking patched version exists, or upgrading would require significant rework, say so plainly, and give your honest read on whether the specific advisory is actually exploitable given how this app uses `react-router` (e.g. no server-side rendering, no untrusted route-building from user input) — so this can be a real risk-accepted decision, not just a deferred label.

---

## Part C — Optional: git-history scrub for the old Groq key (operator decision)

This has been flagged as low-urgency since the old key is confirmed invalid, but it's still sitting in git history on `main`/`origin/main` across 3 commits (`0bc659c3bbc2`, `222f3f26d939`, `b77df04f3bf3`).

**OPERATOR DECISION:** `[ TO BE FILLED IN BY TANISHQ BEFORE SENDING THIS SPEC — choose (a) or (b) and delete the other line ]`
- (a) **Skip this for now.** Leave git history as-is; revisit only if/when the repo is made public or shared more widely.
- (b) **Go ahead with the scrub.** Use `git filter-repo --replace-text` (or BFG Repo-Cleaner) to remove the key string from every commit that contains it, then `git push --force-with-lease`. Before doing this, confirm there's no other active clone/collaborator who'd be broken by a force-push (if there is, that needs a heads-up first). Paste the before/after `git branch -a --contains <old-key-fragment>` check (should return nothing after the scrub).

---

## Part D — Optional: local `db-1` Postgres 15.4 → 18 volume migration (operator decision)

Neon (the actual production database) is already on Postgres 18 — this item is purely about dev-environment parity for local `db-1`, which still runs on the old `ankane/pgvector:v0.5.1` (PG 15.4) data volume even though `docker-compose.yml` now points at `pgvector/pgvector:pg18`.

**OPERATOR DECISION:** `[ TO BE FILLED IN BY TANISHQ BEFORE SENDING THIS SPEC — choose (a) or (b) and delete the other line ]`
- (a) **Skip this for now.** Leave local `db-1` on PG 15.4; it still works fine for local dev/testing, and Neon is what actually matters for production parity.
- (b) **Go ahead with the migration.** `pg_dump` the current local `db-1` data, bring up a fresh `pgvector/pgvector:pg18` container with a new volume, `pg_restore` into it, confirm table counts match before/after (same style as the Neon backup/restore checks earlier in this project), then swap `docker-compose.yml` to point at the new volume and confirm the full dev stack comes up healthy.

---

## Part E — Final sanity pass and STATUS.md update

Once Parts A and B are done (and C/D are either completed or explicitly skipped per the operator's choice above):
- Run the full backend test suite and frontend build one final time; paste both raw results.
- Update `docs/verification/STATUS.md` to reflect: the two stale-reference bugs fixed (and the broader sweep's result), the `react-router` decision/outcome, and whatever was decided for Parts C and D. **Paste the full verbatim content of the updated file in your report** — same rule as always, no pointer to the file path.
- Give one final, honest summary list of anything from this entire audit-and-remediation arc that remains open or deferred (there should be very little left — Telegram/Twilio live tests and the 30-minute soak test are expected to still be there; anything else should be called out explicitly).

---

## Note — not part of this spec, but needs your own action

Your Gmail OAuth connection (`tcjexample@gmail.com`) has expired (`needs_reconnect`, the 7-day Testing-mode refresh-token limit from CI-7). This isn't something Antigravity can fix — it needs you to go through the Google consent flow again. Once you've reconnected it, the two leftover test Gmail messages (`1a25b0e475dc0a43`, `1a25b0f5ba0f250c`) from the earlier audit can finally be cleaned up (or left as-is, per your earlier call) — let me know when that's done and I'll fold the final cleanup into whatever comes next.
