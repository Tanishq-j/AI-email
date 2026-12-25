# MAILEO — SPEC PHASE 1: DATA MODEL AND AGENT SCAFFOLD

**Read `maileo_plan_multiagent_architecture_overview.md` in full before starting this spec.** This phase builds the foundation (schema + empty agent scaffold) that Phases 2–5 will fill in. Nothing in this phase should contain real classification, mapping, or dispatch logic yet — it is deliberately a structural phase.

Standing rule applies throughout this entire multi-phase extension, same as the rest of this project: **no "Done"/"Verified" claim without the actual raw evidence (migration output, query results, test output) pasted back.**

---

## Part 1 — New database schema

Design and create a new migration, `015_projects_tasks_and_agent_scaffold.sql`, adding:

### 1.1 `projects` table
Columns (propose exact types/constraints consistent with existing conventions in `001`–`014`, but must include at minimum):
- `id` (UUID, PK)
- `organization_id` (UUID, FK to the existing tenant/org table, NOT NULL) — this table **must** be tenant-scoped like every other table in this project.
- `name` (text, NOT NULL)
- `description` (text, nullable)
- `status` (text, e.g. `active`/`archived`, with a `CHECK` constraint — follow the same `CHECK`-constraint convention used elsewhere in this project, e.g. `llm_usage.outcome`)
- `created_by` (nullable FK to user/identity table — null if auto-created by the Context Agent, set if a human manually created it)
- `creation_source` (text, `CHECK` constrained to e.g. `'auto'` / `'manual'`)
- `created_at`, `updated_at` (timestamptz)

### 1.2 `tasks` table
- `id` (UUID, PK)
- `organization_id` (UUID, FK, NOT NULL, tenant-scoped)
- `project_id` (UUID, FK to `projects`, NOT NULL)
- `title` (text, NOT NULL)
- `description` (text, nullable)
- `status` (text, `CHECK` constrained, e.g. `todo`/`in_progress`/`done`/`blocked`)
- `due_date` (timestamptz, nullable)
- `source_type` (text, `CHECK` constrained — e.g. `'email'`/`'slack'`/`'jira'`, matching whatever platform types already exist elsewhere in the schema)
- `source_reference` (text or jsonb — enough to trace back to the originating email/message/issue; propose the exact shape based on how `ingested_messages`/`context_chunks` already reference their sources, for consistency)
- `created_at`, `updated_at` (timestamptz)

### 1.3 `schedule_items` table
- `id` (UUID, PK)
- `organization_id` (UUID, FK, NOT NULL)
- `project_id` (UUID, FK to `projects`, NOT NULL)
- `task_id` (UUID, FK to `tasks`, nullable — a schedule item may or may not be tied to a specific task)
- `title` (text, NOT NULL)
- `scheduled_for` (timestamptz, NOT NULL)
- `duration_minutes` (integer, nullable)
- `created_at`, `updated_at` (timestamptz)

### 1.4 `project_source_links` table
A mapping table recording which inbound items (emails, Slack messages, Jira issues) are linked to which project — this is what Phase 2's Context Agent will populate.
- `id` (UUID, PK)
- `organization_id` (UUID, FK, NOT NULL)
- `project_id` (UUID, FK to `projects`, NOT NULL)
- `source_type` (text, `CHECK` constrained, same values as `tasks.source_type`)
- `source_reference` (text or jsonb, same shape as `tasks.source_reference`)
- `mapped_at` (timestamptz)
- `mapping_confidence` (numeric or text, nullable — leave room for the Context Agent to record how confident it was, for later review/debugging)

### 1.5 RLS and grants
For **all four tables above**: add `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, a tenant-isolation RLS policy matching the exact pattern used for every other tenant-scoped table in `005`/`007`/`014` (the `organization_id = current_setting('app.current_org_id')::uuid`-style policy), and the appropriate `GRANT`s for `maileo_app`/`maileo_system`. Do not defer this to a later phase — per the master plan, RLS is mandatory from the start, not bolted on later.

### 1.6 Verification
- Apply the migration to local `db-1` and paste the raw output.
- Run the same live cross-tenant RLS matrix test style as `phase_02.md`/the `014` migration check (as `maileo_app`, with `app.current_org_id` set to org B, attempt `SELECT`/`UPDATE`/`DELETE`/`INSERT` against org A's rows in all four new tables) and paste the raw `SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True` style output for each table.
- Do **not** apply this migration to remote Neon yet — that happens only after the operator has reviewed this phase's full report, consistent with how every other migration in this project has been rolled out (local first, Neon only after review).

---

## Part 2 — LangGraph supervisor scaffold (structural only, no real logic yet)

### 2.1 Research/confirm the right LangGraph primitive
Before writing any code, confirm which LangGraph construct best fits "one graph, main agent as supervisor, two callable sub-agents" — this project's `requirements.txt`-pinned LangGraph version should be checked against current LangGraph documentation for its supervisor/multi-agent support (e.g. `langgraph-supervisor`, subgraphs-as-nodes, or tool-wrapped agent calls). State which approach you're using and why, including the LangGraph version currently pinned in this project and whether it needs to change to support this pattern (flag any version bump as a proposal, since dependency changes have caused real problems in this project before — don't silently bump it).

### 2.2 Create stub sub-agents
- Create a new module/package for the **Platform Agent** (e.g. `backend/app/agents/platform_agent/`) with a minimal LangGraph-compatible agent that, for now, simply logs that it was invoked and returns a placeholder response. No real Slack/Jira logic yet — that's Phase 3.
- Create a new module/package for the **Context Agent** (e.g. `backend/app/agents/context_agent/`) with the same minimal placeholder behavior. No real classification/mapping logic yet — that's Phase 2.
- Wire both into the existing main agent graph as callable sub-agents using the pattern chosen in 2.1, **without changing any of the existing 4 nodes' real behavior yet**. The goal of this phase is purely to prove the supervisor pattern mechanically works — the main agent can successfully route a trivial request to each stub and get a response back — before any real logic is layered in.

### 2.3 Verification
- Write a minimal end-to-end test that sends a sample input through the main agent graph, confirms it routes to each stub sub-agent at least once, and that each stub's placeholder response is correctly received back by the supervisor. Paste the real test output.
- Confirm the full existing backend test suite still passes unchanged (131+ tests, same as the last closeout) — this phase must not break anything that currently works. Paste the raw output.
- Confirm the backend container still starts and `/health/ready` returns `200`.

---

## Part 3 — What NOT to do in this phase

- Do not implement real Slack/Jira migration into the Platform Agent yet (Phase 3).
- Do not implement real classification or project-mapping logic in the Context Agent yet (Phase 2).
- Do not touch the approval gate, dispatcher, or any existing dispatch logic — this phase is additive only.
- Do not apply the new migration to remote Neon without the operator's review of this phase's report first.
- Do not build any frontend UI yet (Phase 5).

---

## Part 4 — Closeout report requirements

Your report for this phase must include, at minimum:
1. The full migration file content (`015_projects_tasks_and_agent_scaffold.sql`).
2. Raw local `db-1` migration apply output.
3. Raw RLS cross-tenant test output for all four new tables.
4. Your stated choice of LangGraph supervisor pattern/primitive, with reasoning, and confirmation of whether any dependency version change was needed (flagged, not silently applied, if so).
5. Raw output of the end-to-end stub-routing test.
6. Raw output of the full existing backend test suite (confirming no regressions).
7. A plain statement of anything in this phase that didn't go as planned, was deferred, or needs the operator's input before Phase 2 starts.
