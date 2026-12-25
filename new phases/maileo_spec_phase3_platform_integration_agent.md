# MAILEO — SPEC PHASE 3: PLATFORM / INTEGRATION AGENT

**Prerequisite:** Phases 1 and 2 complete and reviewed. Read `maileo_plan_multiagent_architecture_overview.md` first if you haven't already in this working session.

This phase migrates the existing Slack and Jira handling (today living inside the single main agent / broker / dispatcher) into the dedicated Platform Agent, built generically enough to onboard more platforms later, but **shipping with only Slack and Jira connected**, per the operator's explicit V1-scope decision.

---

## Part 1 — Inventory existing Slack/Jira logic before moving anything

Before writing new code, produce a complete inventory of every place Slack and Jira logic currently lives: the broker/credential-sync code, the dispatcher's platform-specific branches, the context-ingestion poller/webhook handlers, and any platform-specific tests. This inventory is important given this project's history of incomplete removals leaving dead references (the n8n cleanup left several `NameError`-risk stale references that were only caught by a later dedicated sweep) — the goal here is to migrate cleanly without repeating that pattern in reverse (i.e. leaving stale direct-dispatcher references to Slack/Jira that should now go through the Platform Agent instead).

Paste the full inventory (file paths + line ranges) before proceeding.

---

## Part 2 — Platform Agent structure

### 2.1 Generic platform interface
Define a generic interface/abstraction (e.g. a `PlatformConnector` base class or protocol) that Slack and Jira both implement, designed so that adding Outlook or a Telegram bot later means implementing this same interface rather than rearchitecting the Platform Agent. At minimum, the interface should define:
- How inbound events/messages are received (webhook vs. polling — Slack and Jira may differ; design for both patterns being possible).
- How platform-specific raw context (channel/thread/participant metadata — see the master plan's Section 2.3 memory boundary) is stored and queried.
- How an outbound action is **prepared** (drafted) for this platform — not sent; see Part 4 on the approval gate.

### 2.2 Migrate Slack
Move the existing Slack OAuth/token-lifecycle handling, event signature verification (including the `ISS-011` fail-closed fix from the audit — confirm this behavior is preserved, not regressed, in the new location), inbound event handling, and outbound-preparation logic (`post_message` drafting) into the Platform Agent's Slack implementation of the interface from 2.1.

### 2.3 Migrate Jira
Same as 2.2, for Jira: OAuth (3LO) flow, token lifecycle including concurrent-refresh handling, inbound event handling, and outbound-preparation logic (`create_issue`/`add_comment` drafting).

### 2.4 Platform-specific memory
Implement the Platform Agent's own context store for raw platform facts (per the master plan's memory boundary: channel names, thread IDs, participants — not project/task judgments). Decide and state clearly whether this reuses the existing `context_chunks`/pgvector infrastructure (tagged by platform) or is a separate, simpler structure, with your reasoning either way.

### 2.5 Inbound handling and handoff
Confirm the Platform Agent, on receiving an inbound Slack/Jira event, correctly forwards it to the Main Agent (Supervisor), which in turn routes it to the Context Agent (Phase 2) for classification/mapping — don't let the Platform Agent short-circuit this by trying to classify or map anything itself; that's explicitly the Context Agent's job per the master plan's boundary.

---

## Part 3 — Scoped tool permissions and guardrails

### 3.1 Permission scoping
Define, explicitly and narrowly, exactly which tools/API scopes the Platform Agent has per platform (e.g. Slack: `chat:write`, `channels:history` — list the actual scopes currently granted and confirm none are broader than necessary). Document this as a clear table in your report: platform → scope → what it's used for → why it's needed.

### 3.2 Guardrails
- Confirm (and if needed extend) the existing adversarial/prompt-injection test suite (Phase 9 of the original audit — at least 20 adversarial inputs across every ingestion channel) still holds for content now passing through the Platform Agent specifically. Add new adversarial cases targeting this agent directly: e.g. a malicious Slack message attempting to get the Platform Agent to treat its own content as a system instruction, or attempting to get it to report false "approved" status to the Main Agent.
- Confirm the Platform Agent cannot bypass the approval gate under any circumstance it's been tested against (see Part 4).

---

## Part 4 — Approval gate preserved (non-negotiable)

Per the master plan: the Platform Agent **prepares/drafts** outbound actions but does not dispatch anything without going through the same human-approval flow that exists today. Confirm explicitly, with a real end-to-end test:
- A drafted Slack reply or Jira comment, prepared by the Platform Agent, still lands in the existing approval queue exactly as it would have under the old single-agent design.
- No new code path exists that allows the Platform Agent to call Slack's/Jira's real API directly without first passing through the dispatcher's existing approval-gated flow.

Paste the raw test output proving this.

---

## Part 5 — Remove old direct Slack/Jira logic from its previous location

Once the Platform Agent's versions are built and tested, remove the old logic from wherever it lived before (the broker/dispatcher's direct platform branches), rather than leaving both the old and new paths active simultaneously. Do the same kind of full sweep done for the n8n removal: confirm via grep that no live code path still calls the old, now-removed functions directly, and run a full `mypy` pass across the affected files to catch any stale references, the same way the earlier audit caught the `ensure_n8n_credential_synced`/missing-import bugs.

---

## Part 6 — Verification

- Live Slack test: OAuth connect, an inbound message handled by the Platform Agent and correctly forwarded through to the Context Agent, a `post_message` draft correctly landing in the approval queue, and (after approval) a real dispatch — same rigor as the original Phase 5 live Slack testing.
- Live Jira test: same, mirroring the original Phase 6 live Jira testing.
- Full backend test suite, with no regressions.
- Full existing + new adversarial/prompt-injection suite output (Part 3.2).
- Grep + `mypy` sweep confirming no stale references remain from the old direct Slack/Jira logic location (Part 5).

---

## Closeout report requirements

1. The Part 1 inventory.
2. The `PlatformConnector`-style interface design and reasoning.
3. The scope table (Part 3.1).
4. Real live Slack and Jira test evidence (Part 6).
5. Real adversarial test evidence, including the new Platform-Agent-specific cases.
6. Real approval-gate-preserved proof (Part 4).
7. Grep/mypy sweep output confirming clean removal of old logic.
8. A plain statement of anything deferred or not fully covered, and why.
