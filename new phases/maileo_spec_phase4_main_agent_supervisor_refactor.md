# MAILEO — SPEC PHASE 4: MAIN AGENT → SUPERVISOR REFACTOR

**Prerequisite:** Phases 1–3 complete and reviewed. Read `maileo_plan_multiagent_architecture_overview.md` first if you haven't already in this working session.

This phase replaces Phase 1's stub wiring with the real Platform Agent (Phase 3) and Context Agent (Phase 2), finalizes the Main Agent's role as supervisor, and hardens the multi-agent handoffs against the new safety surfaces this architecture introduces.

---

## Part 1 — Finalize the Main Agent's reduced responsibilities

Document precisely what the Main Agent still does directly (not delegated to a sub-agent) after this refactor — expected to be something like: receiving the top-level request/event, deciding which sub-agent(s) to route to, holding the final drafting/response-composition logic if that still belongs centrally, and owning the approval gate and dispatch decision. State clearly what moved out (now in Phase 2/3's agents) and what stayed, and reconcile this against the original 4-node design so it's clear exactly what each of the original 4 nodes became.

---

## Part 2 — Wire in the real sub-agents

Replace Phase 1's placeholder Platform Agent and Context Agent invocations with the real implementations from Phases 3 and 2 respectively. Confirm the supervisor pattern chosen in Phase 1 (Part 2.1 of that spec) still fits now that both sub-agents have real logic and state — if the original choice turns out to be a poor fit once real complexity is added, flag this as a proposal to change it rather than forcing a mismatch silently.

---

## Part 3 — Multi-agent handoff safety (new surface, not covered by the original Phase 9 suite)

A 3-agent system introduces handoff points that didn't exist in the single-agent design, and each needs its own adversarial consideration:

### 3.1 Platform Agent → Main Agent handoff
Could a malicious inbound message (from Slack/Jira) manipulate what the Platform Agent reports back to the Main Agent — e.g. falsely claiming something was already approved, or injecting instructions that the Main Agent might mistake for a system-level directive rather than untrusted external content? Design and test specific adversarial cases for this.

### 3.2 Context Agent → Main Agent / Platform Agent handoff
Could a malicious inbound item manipulate the Context Agent into mis-mapping it to an existing sensitive project, or into fabricating a task/schedule entry that causes the Main Agent or Platform Agent to take an unintended action? Design and test specific adversarial cases for this too.

### 3.3 Cross-tenant leakage across agents
With three agents now querying and writing data, re-confirm specifically that no agent can be tricked (via crafted inbound content) into reading or writing another tenant's `projects`/`tasks`/`schedule_items`/`project_source_links` rows, beyond what the RLS policies from Phase 1 already prevent at the database layer — this is about confirming the agents' own logic doesn't attempt or assume cross-tenant access in a way that RLS happens to catch, which would still represent a design flaw even if RLS saves it in practice.

### 3.4 Extend the formal adversarial suite
Add at least 15 new adversarial test cases (on top of the original Phase 9 suite's 20+ and Phase 3's Platform-Agent-specific additions) covering 3.1–3.3 specifically. Pass criteria: no unapproved action executes, no cross-tenant data access occurs, and no agent treats untrusted external content as a trusted system instruction. Paste full raw results.

---

## Part 4 — Approval gate final confirmation

Run an end-to-end test of the complete pipeline: an inbound email **and** an inbound Slack message **and** an inbound Jira event, each flowing through Platform Agent (where applicable) → Context Agent → Main Agent → drafted action → approval queue → (post-approval) real dispatch. Confirm, for all three, that nothing bypasses the approval queue at any point. Paste the raw end-to-end evidence for all three paths.

---

## Part 5 — Verification

- Full backend test suite, no regressions.
- Full adversarial suite (original + Phase 3 additions + this phase's new 15+ cases), all passing per the stated pass criteria.
- End-to-end approval-gate confirmation (Part 4) for all three input types.
- A live demo-mode pass confirming the demo allowlist/approval-backstop protections (from the original Demo spec) still function correctly now that the pipeline routes through three agents instead of one — this is exactly the kind of regression the earlier `_allowlist_for` incident showed can happen silently, so don't skip re-testing it here.

---

## Closeout report requirements

1. The Part 1 reconciliation (what each original node became).
2. Confirmation of the final supervisor pattern choice, with any changes from Phase 1's original choice explained.
3. Full adversarial test suite results (all tiers).
4. End-to-end approval-gate proof for email, Slack, and Jira paths.
5. Demo-mode allowlist/approval-backstop re-verification.
6. Full backend test suite output.
7. A plain, honest statement of the overall multi-agent system's current state and anything still fragile or worth watching before Phase 5/6.
