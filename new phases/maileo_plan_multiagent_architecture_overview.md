# MAILEO — MASTER PLAN: MULTI-AGENT ARCHITECTURE EXTENSION

**Purpose of this file:** this is the planning document for a major architectural extension to Maileo, written before the detailed phase-by-phase implementation specs. Read this first, in full, before starting any phase spec. It records the design decisions already made by the operator, the target architecture, the delivery order, and the rules that apply across every phase.

---

## 1. Why this extension

Today, Maileo runs a single LangGraph agent with 4 nodes doing everything: ingest, classify, draft, and (post-approval) dispatch. This extension splits that into a **3-agent system** using LangGraph's supervisor/multi-agent pattern, so Maileo becomes a genuinely multi-agent project, with clearer separation of concerns, better scalability as more platforms are added, and a new first-class feature: an automatically-maintained, project-organized task/schedule list.

---

## 2. Target architecture

### 2.1 The three agents

1. **Main Agent (Supervisor).** This is the evolution of today's single agent. It no longer does everything itself — it **routes** work to the two sub-agents below (as callable sub-agents/tools within one LangGraph graph, not as separate independent services), owns the overall classification/drafting decision logic that doesn't belong to either sub-agent, and is the **sole owner of the approval gate** — nothing is dispatched anywhere without passing through the same human-approval flow that exists today.

2. **Platform/Integration Agent ("Platform Agent").** Owns every external platform connection: Slack and Jira today; Outlook, a personal Telegram bot, and others later. Responsibilities:
   - Holds **platform-specific raw context**: channel/group names, thread IDs, participant lists, message history metadata — facts *about* the platform, not judgments about which project something belongs to.
   - Has the actual tool access and credentials for each platform, scoped down per-platform and guardrailed (see Phase 3 for the specific permission model).
   - Receives **inbound** messages/events from connected platforms (not just handling outbound dispatch) and forwards them to the Main Agent / Context Agent for processing.
   - **Does not decide dispatch on its own.** It prepares/drafts platform actions (a Slack reply, a Jira comment) but every outbound action still goes through the Main Agent's approval gate before anything is sent. Full autonomous send is explicitly deferred to a future phase, not part of this extension.

3. **Context/Project-Mapping Agent ("Context Agent").** Owns the "what does this actually relate to" problem:
   - Maintains **projects** as first-class entities (see Section 3 below).
   - Maps every inbound item (email, Slack message, Jira issue/comment) to the correct project (or decides it doesn't belong to any project — see classifier requirements in Section 4).
   - Owns the **task/schedule** feature: deriving, maintaining, and updating a task list and schedule per project from mapped inputs.
   - Is the **single source of truth** for project/task mapping. The Platform Agent never independently decides "this Slack channel = project X" — it only tags/forwards raw platform facts; the Context Agent does the actual mapping. This boundary is intentional and exists specifically to avoid two agents disagreeing about what a message is "about."

### 2.2 Multi-agent pattern

Implemented as **one LangGraph graph using the supervisor pattern**: the Main Agent graph has the Platform Agent and Context Agent as callable sub-agents (LangGraph subgraphs or tool-wrapped agents, whichever fits LangGraph's current supervisor/multi-agent primitives best — this choice is made explicitly in Phase 4, not assumed here). This is **not** three independent services communicating over a queue/API — keeping it as one graph keeps the approval gate centrally enforceable and avoids three agents each making independent judgment calls that could drift out of sync.

### 2.3 Memory/context boundary (to avoid duplication/drift)

- **Platform Agent memory** = raw, platform-specific facts only: channel names, thread/message IDs, participant lists, platform-side metadata. No project/task judgments live here.
- **Context Agent memory** = the project/task mapping layer: which project an inbound item belongs to, the task list and schedule per project, and the reasoning/evidence for why an item was mapped where it was.
- Any time the Platform Agent needs to know "what project is this channel associated with," it queries the Context Agent — it does not maintain its own separate copy of that mapping.

---

## 3. Projects as a first-class entity

- **Projects** (also referred to as "spaces") are a new entity in Maileo's data model, used to group related information, context, tasks, and schedule items.
- **Creation:** Mostly automatic — the Context Agent creates a project when it identifies a new, legitimate thread of work from incoming mail/messages that doesn't map to any existing project. Users can also **manually** create a project/space themselves.
- **What must NOT create a project:** spam, advertisements, and anything the classifier marks as FYI/informational-only. This means the existing mail/message classifier needs to be **strong and complete enough to reliably distinguish** "this is real, actionable work" from "this is noise" before project auto-creation can be trusted — see Section 4.
- Each project holds: its own context/information store, its task list, and its schedule, plus a mapping back to whichever platform threads/channels/emails contributed to it.

---

## 4. Classifier requirements (cross-cutting, addressed primarily in Phase 2)

The existing classifier (built for drafting responses) needs to be evaluated and likely strengthened for this new purpose: deciding whether an inbound item is (a) legitimate project/task-relevant work, (b) FYI/informational with no action needed, or (c) spam/advertising/noise. Only (a) should ever lead to project creation or task extraction. This is flagged as a dedicated sub-phase (Phase 2) rather than an assumption that the current classifier is good enough.

---

## 5. New feature: Task & Schedule

- Maileo should automatically build and maintain a **task list and schedule**, organized by project, derived from incoming emails and platform messages.
- **No UI for this exists today.** A new frontend surface needs to be designed and built (Phase 5) — this is a genuinely new feature, not just a backend data model.
- Tasks/schedule items should be attributable: it should be possible to see which email/message/platform-event a given task came from.

---

## 6. Delivery phases

Delivered in this order, each with its own detailed spec file (listed with the intended filename):

| Phase | Name | Summary | Spec file |
| :--- | :--- | :--- | :--- |
| **1** | Data model & agent scaffold | New schema (`projects`, `tasks`, `schedule_items`, mapping tables), RLS for all new tables, and the initial LangGraph supervisor scaffold (empty/stub sub-agents wired in) before any real logic moves. | `maileo_spec_phase1_data_model_and_agent_scaffold.md` |
| **2** | Context/Project-Mapping Agent | Classifier strengthening (legitimate vs FYI vs spam), project auto-creation logic, inbound-item-to-project mapping, task/schedule derivation logic (backend only, no UI yet). | `maileo_spec_phase2_context_and_project_mapping_agent.md` |
| **3** | Platform/Integration Agent | Migrate Slack + Jira handling into the dedicated Platform Agent (both inbound and outbound-preparation), platform-specific memory, scoped tool permissions and guardrails, built generically for future platforms but shipping only Slack+Jira. | `maileo_spec_phase3_platform_integration_agent.md` |
| **4** | Main Agent → Supervisor refactor | Convert the existing 4-node agent into the supervisor, wire in the real Platform and Context agents (replacing Phase 1's stubs), preserve the approval gate as the sole dispatch path, extend the existing prompt-injection/adversarial test suite to cover agent-to-agent handoffs. | `maileo_spec_phase4_main_agent_supervisor_refactor.md` |
| **5** | Task/Schedule feature + UI | Build the actual user-facing task list/schedule view (new frontend page(s)), wired to the Context Agent's data. | `maileo_spec_phase5_task_schedule_feature_and_ui.md` |
| **6** | Multi-agent testing & verification | A dedicated audit pass (same rigor/style as the full-project audit) for everything built in Phases 1–5: RLS/tenant isolation on new tables, live Slack/Jira testing through the new Platform Agent, cross-agent memory isolation tests, classifier accuracy evaluation, and task/schedule UI QA. | `maileo_spec_phase6_multiagent_testing_and_verification.md` |

Phases must be done in this order — each later phase depends on structures or decisions from the one(s) before it. Do not skip ahead or merge phases without flagging it as a proposal first.

---

## 7. Rules that apply across every phase (carried over from the rest of this project)

- **No code is written by Claude directly.** Every phase is delivered as a detailed `.md` spec for Antigravity to implement from.
- **No "Done"/"Verified" claim is accepted without raw evidence** (actual command output, diffs, query results) — this applies to every phase's closeout report exactly as it has throughout this project.
- **Operator-reserved decisions stay proposals**, never unilateral calls by Claude or Antigravity: this includes anything about autonomous dispatch permissions, new platform connections beyond Slack/Jira, cost-affecting choices (e.g. a new LLM call volume from a 3rd agent), and any schema change touching existing verified tables.
- **Tenant isolation (RLS) is mandatory** for every new table from Phase 1 onward — this is not an afterthought bolted on in Phase 6, it must be designed in from the start and then independently re-verified in Phase 6.
- **The approval gate is non-negotiable** for this entire extension. No phase should grant the Platform Agent (or any agent) the ability to dispatch an external action without human approval, unless a future, separate, explicitly-operator-approved spec changes that.
- **Prompt-injection/adversarial safety must be re-considered for the multi-agent handoffs specifically** — a 3-agent system creates new surfaces (e.g. a malicious inbound Slack message attempting to manipulate the Context Agent's project-mapping, or the Platform Agent passing attacker-controlled content as if it were trusted system output to the Main Agent). This is explicitly addressed in Phase 4 and re-tested in Phase 6, not assumed to be covered by the original Phase 9 suite.

---

## 8. Open items still needing your input before later phases

These don't block starting Phase 1, but should be answered before Phase 2/5 respectively:
- **Classifier threshold/definition:** what exactly counts as "legitimate" enough to spawn a project? (e.g. does a single email need an explicit action request, or is an ongoing thread with 2+ back-and-forth messages enough?) This will be proposed concretely in Phase 2's spec, but you should expect to review and adjust it.
- **Task/schedule UI preferences:** any existing design language/component library preferences for the new frontend page(s), or should Phase 5 propose a design from scratch consistent with the existing frontend?
- **Manual project creation UX:** should users be able to manually create a project from the existing frontend as part of this extension, or is that acceptable to defer slightly past Phase 5's initial cut?

---

Proceed to `maileo_spec_phase1_data_model_and_agent_scaffold.md` as the first implementation spec.
