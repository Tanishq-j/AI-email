# PROMPT FOR ANTIGRAVITY: Full Codebase & Implementation Audit — Project "Maileo"

## Context (read first, do not skip)

You are the coding agent for an existing project called **Maileo** — an "Autonomous OS for enterprise communication" that automates email intake/parsing, calendar scheduling, and cross-platform actions (Slack, Jira, Notion, Outlook, MS Teams) using an agentic stack (LangGraph/LangChain + RAG + Redis + n8n), with a goal of local-first hosting (OpenClaw framework).

I am resuming work on this project after a gap. I do **not** fully trust my own memory or prior documentation of what's actually implemented versus what was only planned/pitched in hackathon materials. **Your job right now is NOT to write new code or implement any new feature.** Your job is to act as an independent, skeptical auditor of the codebase that currently exists in this workspace, and report back the ground truth so a human (me) and another AI (Claude, in a separate chat) can use your findings to plan the next development steps.

Treat anything I say above as unverified claims to be checked against the actual code, not as facts you should assume are true.

---

## Your Task: Produce a Complete, Evidence-Based Technical Status Report

Go through the entire current repository/workspace and produce a single, well-organized Markdown report with the sections below. For every claim you make, cite the specific file path(s), function/class names, or config entries that support it. If you cannot find evidence for something, say so explicitly — do not infer, assume, or fill gaps with what "should" be there based on the project's stated goals. Flag anything you are uncertain about as uncertain rather than guessing.

### 1. Repository Map
- Full directory/file tree (reasonable depth — collapse large generated/dependency folders like `node_modules`, `.venv`, `__pycache__`).
- One-line purpose for every top-level folder and every non-trivial file.
- Identify which parts of the tree are actively used vs. dead/unused/experimental code or leftover scratch files.

### 2. Tech Stack & Dependencies — As Actually Installed/Used
- List every language, framework, and library actually imported/used in the code (not just mentioned in README/docs), with versions pinned in lockfiles/requirements/package.json.
- Call out any mismatch between what's documented (e.g., README, docstrings, comments) and what's actually imported or wired up in code.
- Specifically confirm or deny, with evidence: Is LangGraph actually used for orchestration? Is LangChain used, and for what? Is there an actual RAG pipeline (what vector store/embedding model)? Is Redis actually connected and used for state, and for what keys/data shapes? Is n8n actually integrated (webhook URLs, workflow JSON files present and referenced by the code)? Is there any OpenClaw-related code, or is that purely conceptual/unused so far?

### 3. Feature-by-Feature Implementation Status
For each of the following, state one of: **Fully implemented & working**, **Partially implemented (describe exactly what works and what's missing/stubbed)**, **Scaffolded only (empty functions/TODOs/placeholder returns)**, or **Not present in code at all** — with file/line evidence for each:
1. Email ingestion (which provider/API — Gmail API, IMAP, Outlook/MS Graph, etc.) and auth flow
2. Email parsing / intent extraction (what model, what prompt, what output schema)
3. Calendar/scheduling automation
4. Multi-agent architecture (how many distinct agents actually exist in code, what are their real responsibilities, how do they hand off to each other)
5. RAG / context retrieval (what gets embedded, what gets retrieved, how retrieval results are used downstream)
6. Redis usage (connection setup, what's actually stored/read, TTLs if any)
7. n8n workflow orchestration (which workflows exist as files, which are actually triggered by the app code, which are orphaned/unused)
8. Attachment / multimodal handling ("Vision Archive" or any OCR/PDF parsing — what library, what's the actual accuracy/testing status if any)
9. Urgency/priority scoring
10. Confidence-based routing / human-in-the-loop staging/approval UI or mechanism
11. Any security/compliance mechanisms actually coded (auth scoping, token handling, input sanitization, audit logging) — versus just planned
12. Error handling / retry / self-healing logic
13. Any frontend/dashboard/UI that exists, what it displays, what's connected to real backend data vs. hardcoded/mock data
14. Tests: what test files exist, what they actually cover, do they pass right now

### 4. Configuration & Environment
- What environment variables / secrets / API keys does the app expect (list the variable names, not the values)? Which integrations will silently fail or fall back to mocks if those aren't set?
- How is the app currently run locally (exact commands) — and do those commands actually work as documented, or did you have to deviate?
- Any Docker/deployment config present, and its current state (working, outdated, broken)?

### 5. Data Models & Schemas
- List the actual data models/schemas used (Pydantic models, DB schemas, JSON schemas for LLM structured output, etc.), with their fields.
- Note any schema inconsistencies between what different parts of the code expect.

### 6. Known Issues, Gaps, and Technical Debt
- Bugs, TODO/FIXME comments, obviously incomplete code paths, commented-out code, hardcoded test data standing in for real integrations, or anything that looks broken when you trace through it.
- Anything that looks like leftover hackathon-demo hardcoding (e.g., a single hardcoded example email/client used to fake a demo) rather than a general solution.

### 7. Git/Version History Signal (if available)
- Roughly when was this last actively worked on (last meaningful commits)?
- Any abandoned branches or in-progress work that never got merged?

### 8. Your Honest Summary
In your own words (not quoting any outside documentation), give a 1-2 paragraph honest assessment: what is this project actually capable of doing right now if someone ran it end-to-end today, and what is the single biggest gap between the documented vision and the working code?

---

## Output Format Requirements
- Single Markdown document, clearly headed per the section numbers above.
- Use tables where listing multiple items with multiple attributes (e.g., feature status table, env var table).
- Be concise but complete — prefer bullet points and tables over long prose paragraphs.
- Do not editorialize about the project's business potential, hackathon history, or market opportunity — this report is purely a technical/code-level audit.
- Do not make any code changes while producing this report.
