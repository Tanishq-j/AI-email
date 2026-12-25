# MAILEO — SPEC PHASE 5: TASK/SCHEDULE FEATURE AND UI

**Prerequisite:** Phases 1–4 complete and reviewed. Read `maileo_plan_multiagent_architecture_overview.md` first if you haven't already in this working session.

This phase builds the actual user-facing surface for the task/schedule data the Context Agent (Phase 2) has been producing since that phase landed. **No UI for this exists today** — this is genuinely new frontend work, not a wrapper around an existing page.

---

## Part 1 — Backend API surface

Before any frontend work, confirm (or build, if not already present from Phase 2) a complete REST API surface for:
- Listing projects (with filters: active/archived, search by name).
- Viewing a single project's detail: its description, linked source items (from `project_source_links`), its tasks, and its schedule items.
- Listing/filtering tasks (by project, by status, by due date range).
- Updating a task's status manually (a user should be able to mark something done/in-progress themselves, not just have it inferred from incoming messages).
- Listing/filtering schedule items (by project, by date range — this should support a calendar-style view).
- Creating a project manually (Phase 2 built the backend logic for this already — confirm the endpoint is complete and documented; this phase is what actually uses it from the UI).

Document the full API surface (paths, methods, request/response shapes) in your report, consistent with how the rest of this project's OpenAPI-documented endpoints work.

---

## Part 2 — Frontend design proposal (present before building)

Since no design language has been specified by the operator for this feature, propose a design consistent with the rest of Maileo's existing frontend (match the component/styling conventions already used in `Dashboard.jsx`, `ConnectionsPage.jsx`, etc. — do not introduce a new unrelated design system). Propose:
- A **Projects** view: a list/grid of projects, each showing name, status, a brief summary, and counts of open tasks/upcoming schedule items.
- A **Project detail** view: the project's tasks (grouped by status, e.g. a simple kanban-style or list-with-status-filter layout — propose which fits better given the existing frontend's patterns), its schedule items (a simple upcoming-items list is sufficient for v1; a full calendar grid is a reasonable "nice to have" but not required unless it's straightforward given existing libraries already in the frontend dependency tree), and the linked source items (so a user can click through to see which email/Slack message/Jira issue a task came from).
- A way to **manually create a project** from the UI (a simple form: name, description).
- A way to **manually update a task's status** from the UI.

Present this design proposal clearly in your report before building, so it can be reviewed — this is explicitly one of the master plan's open items (Section 8) the operator wants to weigh in on.

---

## Part 3 — Build the frontend

Once the design proposal is reviewed (if this spec is being executed in one continuous pass without a review pause, build the proposal as stated and flag clearly in the report that it was built without a separate review checkpoint, so the operator can request changes afterward if needed):
- Build the Projects list view, Project detail view, and the manual-create/manual-update interactions, following existing frontend conventions (routing via `react-router-dom` — now on the patched `7.18.8`, state management patterns, API-calling conventions already used elsewhere in the frontend).
- Add navigation to reach this new feature from the existing app shell (wherever makes sense given the current navigation structure — propose and state where).

---

## Part 4 — Verification

- `npm run build` succeeds, paste raw output.
- A browser-automated end-to-end pass (same style as the original Phase 12 frontend QA): load the Projects view, open a project's detail, manually create a test project, manually update a task's status, confirm no console errors, paste screenshots/evidence the same way Phase 12 did.
- Confirm RLS/tenant isolation holds at the API layer for all new endpoints (a user from org A cannot see org B's projects/tasks/schedule items via these new endpoints) — a focused test, not a full re-run of everything.
- Confirm the full existing backend + frontend test/build suite still passes with no regressions.

---

## Closeout report requirements

1. The documented backend API surface (Part 1).
2. The design proposal (Part 2), clearly separated from the build report so it can be reviewed on its own.
3. Real build output and browser QA evidence (Part 4).
4. RLS/tenant-isolation confirmation for the new endpoints.
5. Full test suite / build output confirming no regressions.
6. A plain statement of anything deferred (e.g. if a full calendar-grid view was judged too large for this pass and a simpler list view was shipped instead, say so explicitly) and why.
