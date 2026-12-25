# MAILEO — SPEC PHASE 2: CONTEXT / PROJECT-MAPPING AGENT

**Prerequisite:** Phase 1 complete and reviewed (schema + stub agents in place). Read `maileo_plan_multiagent_architecture_overview.md` first if you haven't already in this working session.

This phase builds the **real** logic for the Context Agent: classifying inbound items as legitimate/FYI/spam, creating and mapping projects, and deriving tasks/schedule items. No UI work in this phase (Phase 5). No real Slack/Jira platform logic in this phase (Phase 3) — this phase can and should be built/tested against **email** ingestion first, since that pipeline already exists and is verified; Slack/Jira inputs get wired in once Phase 3 lands, as a follow-up integration step at the end of this phase (Part 5).

---

## Part 1 — Classifier strengthening: legitimate vs. FYI vs. spam/advertising

### 1.1 Audit the current classifier
Before changing anything, document exactly what the current classification step (in the existing 4-node agent) does today: what labels/categories it currently produces, what prompt/logic drives it, and what its current accuracy looks like if there's any existing eval data (reference Spec 04's `context eval` Recall@5 work as precedent for how this project measures classifier quality, but note that's a retrieval metric, not a classification-accuracy metric — these are different things and this phase needs its own eval approach).

### 1.2 Define the new classification taxonomy
Propose (and get it right the first time, since project auto-creation depends on this) a three-way classification for every inbound item:
- **Legitimate/actionable:** real work — an actual request, task, question requiring a response, or an ongoing substantive thread. This is the only category that can trigger project creation or task extraction.
- **FYI/informational:** real but not actionable — a notification, a receipt, a calendar confirmation, a status update needing no response. Should not spawn a project.
- **Spam/advertising/noise:** marketing, newsletters, phishing-adjacent content, anything not representing genuine work. Should never spawn a project and should not be stored in project context.

State explicitly what signal(s) the classifier uses to distinguish these (e.g. sender reputation/history, presence of an explicit question or request, thread length/back-and-forth pattern, existing classification signals already used elsewhere in the LLM gateway). Propose a concrete, falsifiable rule set, not just "the LLM decides" — e.g. "a single unreplied email with no question and no prior thread history defaults to FYI unless X," since this is the kind of rule the operator explicitly asked to review (see the master plan's Part 8 — "classifier threshold/definition" is an open item the operator wants to weigh in on). **Present this rule set clearly in your report as a proposal section, separate from the rest of the implementation, so it can be reviewed and adjusted before being treated as final.**

### 1.3 Build an evaluation set
Build a small labeled evaluation set (similar in spirit to the `context eval` fixture set from Spec 04, which was flagged as statistically coarse at only 15 queries — don't repeat that mistake here; aim for a meaningfully larger set, e.g. 60+ items spanning all three categories) and report accuracy/precision/recall per category. Paste the real evaluation run output, not just a summary number.

---

## Part 2 — Project entity logic

### 2.1 Auto-creation
When an inbound item is classified as legitimate/actionable and does not match any existing project (see 2.2 for matching logic), create a new `projects` row (per Phase 1's schema) with `creation_source = 'auto'`. Propose how the project's `name`/`description` get populated (e.g. LLM-summarized from the triggering item) and show example output on real or realistic sample input.

### 2.2 Matching existing projects
Define and implement the logic for deciding whether an inbound item belongs to an **existing** project rather than spawning a new one. Propose your matching approach (e.g. semantic similarity against existing projects' stored context via the existing pgvector embedding infrastructure from Spec 04, combined with explicit signals like matching Jira project keys or Slack channel IDs already linked via `project_source_links`) and show real examples of it correctly distinguishing two different ongoing projects from the evaluation set in 1.3.

### 2.3 Manual creation
Implement a basic (backend-only, no UI yet — Phase 5 builds the UI) API endpoint for manually creating a project, consistent with how other resources in this project expose CRUD endpoints (follow existing router conventions). This just needs to exist and work via a direct API call in this phase; the UI to use it comes in Phase 5.

### 2.4 Writing to `project_source_links`
Every time an item is mapped to a project (auto or otherwise), write the corresponding row to `project_source_links`, including a `mapping_confidence` value, per Phase 1's schema.

---

## Part 3 — Task and schedule derivation

### 3.1 Task extraction
For items classified as legitimate/actionable, extract candidate tasks (if any are identifiable — not every actionable email necessarily contains a discrete task) and write them to the `tasks` table from Phase 1, linked to the correct project. Show real example extractions against the evaluation set from 1.3.

### 3.2 Schedule derivation
Where an inbound item implies a date/time commitment (a deadline mentioned in an email, a meeting reference, a due date), populate `schedule_items`. Be explicit about what counts as "implies a date/time" vs. what doesn't, and show real examples.

### 3.3 Updates, not just creation
Consider and implement the case where a later message updates an existing task's status (e.g. a reply saying "done" or "this is no longer needed") rather than always creating new tasks — propose how this is detected and handled.

---

## Part 4 — Context Agent wiring (replacing Phase 1's stub)

Replace the Phase 1 placeholder Context Agent logic with the real classification/mapping/task-extraction pipeline built above, invoked from the Main Agent (Supervisor) per the scaffold wired in Phase 1. Do not yet touch the Platform Agent (still a stub from Phase 1) or the Main Agent's existing dispatch/approval logic.

---

## Part 5 — Verification

- Run the full evaluation set from 1.3 end-to-end through the real pipeline (classification → project mapping → task/schedule extraction) and paste the complete raw results, including any misclassifications, with your own honest assessment of where it's weak.
- Confirm RLS still holds for all newly-written `projects`/`tasks`/`schedule_items`/`project_source_links` rows (a quick re-run of the Phase 1 cross-tenant test is sufficient here, not a full new test suite).
- Confirm the full existing backend test suite still passes with no regressions.
- Note explicitly: this phase has been built and tested against **email** input. Once Phase 3 (Platform Agent) lands, a short follow-up pass will be needed to confirm Slack/Jira-originated items flow through this same classification/mapping/task pipeline correctly — flag this as a known follow-up, don't try to wire it in now while Phase 3 doesn't exist yet.

---

## Closeout report requirements

1. The classifier taxonomy and rule-set proposal (Part 1.2), clearly marked as "proposal — needs operator review."
2. Real evaluation results (Part 1.3 and Part 5).
3. Real examples of project auto-creation, matching, task extraction, and schedule derivation (Parts 2–3).
4. RLS re-verification output.
5. Full backend test suite output.
6. A plain list of weaknesses/edge cases found during evaluation that the operator should know about before this is trusted in production.
