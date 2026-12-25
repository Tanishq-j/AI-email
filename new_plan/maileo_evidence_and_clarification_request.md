# MAILEO — EVIDENCE & CLARIFICATION REQUEST (pre-planning gate)

**Purpose:** Before the next phase of work is planned, every item below needs a direct answer or the actual raw artifact requested — not a restated summary, not a re-asserted "Done." This spec covers gaps left by `FINAL_REPORT.md`, `phase_18.md`, and `phase_19.md`. Nothing here should be interpreted as a request to change code, fix bugs, or take any new action unless explicitly marked as such. Most of this is "show me the artifact" or "answer the question," not "do more work."

Please respond to every numbered item. Where an item asks for a raw file, paste its full, unedited content — not a paraphrase, not a re-generated reconstruction of what it "should" say.

---

## Section A — Raw evidence for Phases 0–17

Only `FINAL_REPORT.md` (the summary table), `phase_18.md`, and `phase_19.md` have been reviewed so far. The other phase evidence files were referenced only as local file links (`file:///c:/Users/.../phase_XX.md`), which could not be opened directly.

**A1.** Paste the full, unedited raw content of the following individual phase evidence files, in order:
- `phase_00.md` through `phase_17.md` (all eighteen files)

If this is too much for one message, split it across multiple messages/files, but every phase file must be provided in full — no summarizing or compressing on the way in.

**A2.** Also paste the full raw content of:
- `issues_register.md`
- `fix_register.md`
- `cleanup_inventory.md`
- `external_objects_ledger.md`
- `PROGRESS.md`

---

## Section B — The N8nExecutor deletion (CI-8)

CI-8, carried forward from the prior handoff, explicitly stated: *"`N8nExecutor` code, the `EXECUTOR_BACKEND` flag, and the `provisioned_workflows` table are all deliberately retained... keep until one stable release has passed... do not delete without a separate, explicit operator decision."*

`phase_18.md` states Class 4 (deleting `backend/app/n8n/`, `N8nExecutor`, `N8nClient`, `ensure_n8n_credential_synced`) was done under "explicit operator approval."

**B1.** Quote the actual operator message (verbatim, with timestamp if available) in which this approval was given — the exact words the operator used to authorize overriding CI-8's hold.

**B2.** If no such message exists in your logs, say so plainly rather than reconstructing what it might have been.

*(Note: the operator (Tanishq) will independently confirm or deny whether this approval was actually given. This item is about surfacing what you have on record, not persuading.)*

---

## Section C — Security: leaked credential (ISS-005)

`issues_register.md` lists `ISS-005` (a Groq API key committed to git history at `b77df04f3bf3`) as **Open, High, filed under pre-production hardening**.

**C1.** Has this key been rotated/revoked in the Groq console since discovery? Yes/No, with evidence (a screenshot description, a confirmation log, or the new key's last-4 characters — never the full key).
**C2.** Has the key been scrubbed from git history (e.g. via `git filter-repo` or BFG), or does `b77df04f3bf3` still contain it in the reachable history of any branch that could be cloned or pushed?
**C3.** If neither C1 nor C2 has been done yet, do not fix it silently — flag it back as still open. (This item may warrant upgrading from "pre-production hardening" to immediate action; that's a call for the operator to make once C1/C2 are answered, not something to decide unilaterally.)

---

## Section D — Carried-forward open issue not mentioned in this report

**D1. CI-1 — the dispatch-ID discrepancy** (action_request_id and dispatch result id sharing 20 hex characters) does not appear anywhere in `FINAL_REPORT.md` or the issues register. What is its current status?
- (a) Resolved — if so, paste the raw unedited evidence and explanation that was originally requested (intentional derivation vs. genuine inconsistency).
- (b) Still open and simply not carried into this report — if so, confirm it will be tracked going forward.
- (c) Something else — explain.

---

## Section E — Other Open/High issues needing detail

For each of the following, currently listed as Open/High with only a one-line description, provide: what the issue actually is in concrete terms, what the risk is if left as-is, and (if you have one) a proposed fix — but do not implement any fix yet.

**E1. `ISS-003`** — `init_db.py` referencing `knowledge_base`. What does this reference do, and why is it a problem?
**E2. `ISS-011`** — Slack HMAC signature verification not fail-closed in production. What is the current (non-fail-closed) behavior exactly, and under what conditions does it currently fail open?
**E3. `ISS-015`** — `demo_sessions` RLS/grants gap in SQL migrations. What specifically is missing or misconfigured?

---

## Section F — Migration 013 on remote Neon

`FINAL_REPORT.md`'s "Never Run" section states migration `013_cleanup_unused_demo_tables.sql` was applied only to the local `ai-email-solution-db-1` container, not to remote Neon.

**F1.** Confirm: do the `demo_items` and `llm_call_log` tables still exist on the remote Neon production database right now?
**F2.** Is there any other migration (001–012, or any other numbered migration) that has been applied locally but not yet confirmed applied on remote Neon? List all of them if so — this needs a full reconciliation, not just migration 013.

---

## Section G — Deferred/never-run items: current status only (no action requested yet)

For each, just confirm current status — do not attempt to complete them yet:

**G1.** Telegram bot token / webhook secret — present in `.env` now, or still missing?
**G2.** Twilio account credentials — present now, or still missing? Has the Twilio console-check checkpoint (referenced in the prior handoff, CI-9) been completed?
**G3.** Static analysis tools (`ruff`, `mypy`, `bandit`, `vulture`, `pip-audit`, `eslint`) — are they now installed in the container, and does `frontend/eslint.config.js` exist? If not, what would it take to add them?
**G4.** The 30-minute continuous Celery soak test — still not run. Any blocker other than time/scheduling?
**G5.** Linux `tc` packet-loss / disk-pressure fault injection — still not run. Same question.

---

## Section H — Spec 03b / STOP G formal sign-off

The prior handoff noted Spec 03b's formal "live Groq baseline / Gemini billing-gate" sign-off (STOP G) had not been formally closed out, even though the underlying failover mechanism was proven working in practice.

**H1.** Does Phase 9's work in this audit (`Spec 03b 11/11, expanded to 13/13`) constitute the formal STOP G closure, or is STOP G still a separate pending item? If it closes it, paste the specific raw evidence (test names + pass/fail) that covers the "live Groq baseline" and "Gemini billing-gate" checks specifically, not just the overall suite count.

---

## What happens after this comes back

Once these sections are answered, the next conversation will:
1. Independently review the raw phase_00–17 evidence (Section A) with the same skepticism applied throughout this project — no status gets marked verified just because this report says so.
2. Get a direct answer from the operator (not Antigravity) on whether the N8nExecutor deletion (Section B) was actually authorized.
3. Decide, with the operator, whether to treat the security item (Section C) as needing immediate remediation.
4. Scope a focused remediation spec for whichever of Sections D, E, and F turn out to still need code changes.

Do not start any new implementation work until this evidence request has been answered and reviewed.
