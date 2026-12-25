# MAILEO — SPEC PHASE 6: MULTI-AGENT SYSTEM TESTING AND VERIFICATION

**Prerequisite:** Phases 1–5 complete. Read `maileo_plan_multiagent_architecture_overview.md` first if you haven't already in this working session.

This is the closing audit pass for the entire multi-agent extension, deliberately mirroring the rigor and structure of the original `maileo_spec_full_project_test_and_cleanup.md` 19-phase audit. The goal is the same: an independently-trustworthy status on everything built in Phases 1–5, not a restated summary of each phase's own closeout claims.

Standing rule, same as always: **every "Verified" claim here needs the actual raw evidence pasted back — a phase's own earlier closeout report is not itself sufficient proof; re-prove it here.**

---

## Part 1 — Independent re-verification of each phase's claims

For each of Phases 1–5, independently re-run (don't just re-read) the key verification steps that phase's own closeout reported, and confirm they still hold on the current, integrated codebase (not in isolation the way each phase tested itself):
- **Phase 1:** RLS cross-tenant tests for `projects`/`tasks`/`schedule_items`/`project_source_links`, re-run fresh.
- **Phase 2:** Re-run the classifier evaluation set (Phase 2 Part 1.3) against the current, fully-integrated pipeline (now receiving Slack/Jira input via the real Phase 3 Platform Agent, not just email as it was tested in isolation during Phase 2) — this is the specific follow-up flagged in Phase 2's spec as needing attention once Phase 3 landed.
- **Phase 3:** Re-run live Slack and Jira tests through the full integrated pipeline (Platform Agent → Context Agent → Main Agent → approval → dispatch), not just the Platform Agent in isolation.
- **Phase 4:** Re-run the full adversarial/prompt-injection suite (original + all additions) against the fully-integrated system.
- **Phase 5:** Re-run the frontend browser QA pass against the fully-integrated system (real backend data flowing through all three agents, not test fixtures).

---

## Part 2 — New, integration-specific tests (not covered by any single phase alone)

### 2.1 Full end-to-end scenario tests
Construct at least 5 realistic multi-step scenarios that exercise the whole system together, e.g.:
- An email thread that evolves into a project, gets a task extracted, and later a Slack message in a related channel gets correctly mapped to the *same* project (not a duplicate).
- A piece of spam/advertising email that correctly does *not* spawn a project.
- A Jira issue update that correctly updates an existing task's status rather than creating a duplicate task.
- A scenario specifically testing the Platform Agent / Context Agent memory boundary from the master plan: confirm the Platform Agent never independently records a project-mapping judgment of its own, and that the Context Agent is the only place such judgments are written.

For each scenario, paste the real step-by-step evidence (what was sent in, what each agent did, what ended up in the database, what the user would see in the UI).

### 2.2 Performance sanity
With three agents now potentially in the loop for every inbound item (vs. one previously), check whether end-to-end latency for a typical inbound item has meaningfully regressed. Paste before/after-style timing evidence if the original single-agent latency baseline is still available for comparison; otherwise establish a fresh baseline and note that no prior comparison point exists.

### 2.3 Failure injection, multi-agent specific
Test what happens when one sub-agent fails or times out (e.g. the Context Agent's classification call fails) — confirm the Main Agent degrades gracefully (e.g. holds the item for manual review rather than silently dropping it or guessing), rather than crashing the whole pipeline or, worse, defaulting to an unsafe action.

---

## Part 3 — Documentation and status reconciliation

- Produce (and paste in full, per this project's standing rule) an updated `docs/verification/STATUS.md` reflecting the new multi-agent architecture, all new tables, and the status of every item in this phase.
- Update `docs/ops/` architecture documentation to reflect the new 3-agent design (mark anything describing the old single-agent design as superseded, following the same in-place-marking convention used for the earlier Postgres/e2-small references).

---

## Part 4 — Final honest summary

Give a clear, final answer to: is this multi-agent extension, as a whole, ready to be considered the new stable baseline for Maileo going forward? If yes, say so plainly with the evidence that supports it. If there are remaining rough edges (performance concerns, classifier accuracy gaps, anything deferred from an earlier phase), list them explicitly rather than letting them quietly disappear — consistent with how the original full-project audit handled its own "Never Run"/open-issues sections.

---

## Closeout report requirements

1. All re-verification evidence from Part 1, for all five phases.
2. All five end-to-end scenario results from Part 2.1, in full step-by-step detail.
3. Performance sanity results (Part 2.2).
4. Failure-injection results (Part 2.3).
5. The full verbatim updated `STATUS.md`.
6. The final honest summary (Part 4).
