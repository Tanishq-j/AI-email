# 00 — Maileo Interview Mastery Pack: Index & Reading Guide

> **30-Second Summary:** This pack prepares you to explain, defend, and extend **Maileo** (an AI email & workflow intelligence platform built with FastAPI, LangGraph, Celery/Redis, Neon Postgres + `pgvector`, and React/Vite) for your **AI & Data Engineer Intern** interview at **AZ4C**. Every claim is tagged `[CODE]`, `[CONFIG]`, `[INFERRED]`, or `[UNKNOWN]`, and every resume number is honestly verified against the repository.

---

## Project Summary
**Maileo** is a multi-tenant AI email and workflow automation platform (`backend/` in Python/FastAPI + `frontend/` in React/Vite). It polls Gmail (and receives Slack/Jira webhooks), runs a 4-node **LangGraph** pipeline (`identity` → `classification` → conditional `researcher` RAG → `planner`) backed by a multi-provider **LLMGateway** (`Groq` → `Gemini` → `OpenRouter` → deterministic rules), retrieves encrypted organizational context from **Neon PostgreSQL 18.7 + `pgvector 0.8.7`** using local ONNX **FastEmbed** (`BAAI/bge-small-en-v1.5`, 384-dim), and dispatches user-approved actions (`send_email`, `create_event`, `freebusy_query`, `post_message`, `create_issue`, `add_comment`) via `DirectExecutor` and **Celery 5.4 + Redis 7**.

---

## Reading Paths (Pick Based on Time Left)

| Path | Time | Files to Read (in order) | Goal |
| :--- | :--- | :--- | :--- |
| **15-Minute Path** | 15 min | `01_PROJECT_OVERVIEW.md` → `05_RESUME_CLAIMS_VERIFICATION.md` → `11_TALK_TRACKS_AND_DEMO.md` | Nail your 60s pitch and avoid getting caught on unverified resume numbers. |
| **60-Minute Path** | 60 min | Core Six (`00`, `01`, `02`, `05`, `10`, `11`) + `12_AZURE_MAPPING.md` | Draw the architecture, answer 60+ Q&As, and map Maileo to Azure/Foundry for AZ4C. |
| **Full Mastery Path** | 2–3 hrs | All files `00`–`14` or `Maileo_Complete_Interview_Mastery_Pack.pdf` | Deep mastery of every concept from basics to code-level internals, flashcards, and quiz. |

---

## File Directory (`INTERVIEW_PREP/`)

| File | One-Line Purpose |
| :--- | :--- |
| `00_README_INDEX.md` | Reading paths, file map, and confidence map. |
| `01_PROJECT_OVERVIEW.md` | Plain-English problem/solution, feature list, tech stack trade-offs, and glossary. |
| `02_ARCHITECTURE.md` | 5 Mermaid diagrams (System, Container, Sequence, LangGraph/ERD, Deployment) + 60s scripts. |
| `03_CODE_WALKTHROUGH.md` | Folder map, 12-file reading path, function signatures, and "where X happens" cheat sheet. |
| `04_FEATURE_DEEP_DIVES.md` | Step-by-step data flows, worked email trace, edge cases, and design trade-offs per feature. |
| `05_RESUME_CLAIMS_VERIFICATION.md` | Line-by-line audit of every resume claim & number with honest interview phrasing. |
| `06_CONCEPTS_PRIMER.md` | Every concept from basics (Beginner → Practitioner → Expert) with analogies & Q&As. |
| `07_METRICS_AND_EVALUATION.md` | Real measured metrics (`93.3% Recall@5`, `131/131` tests, latencies) vs missing evals. |
| `08_SECURITY_RELIABILITY_OBSERVABILITY.md` | Threat model, RLS, Fernet encryption, idempotency, at-most-once dispatch, logging. |
| `09_LIMITATIONS_AND_IMPROVEMENTS.md` | 10 honest limitations + "if I had 1 more week" and "100x scale" answers. |
| `10_INTERVIEW_QA.md` | 64 categorized interview Q&As (L1/L2/L3) in first-person voice + AZ4C Azure questions. |
| `11_TALK_TRACKS_AND_DEMO.md` | 30s/60s/3m pitches, whiteboard script, demo script, 3 STAR stories, phrases to avoid. |
| `12_AZURE_MAPPING.md` | Component-by-component mapping of Maileo to Azure, Fabric, Foundry, and Agent Framework. |
| `13_FLASHCARDS_AND_QUIZ.md` | 40 flashcards, 15 MCQs, and 5 "spot the bug / explain this snippet" exercises. |
| `14_OPEN_QUESTIONS_FOR_USER.md` | Items marked `[UNKNOWN]` or `NEEDS USER INPUT` to clarify from your own memory. |
| `MAILEO_MASTER_INTERVIEW_GUIDE.md` | Combined master markdown guide for continuous reading. |
| `Maileo_Complete_Interview_Mastery_Pack.pdf` | Full formatted PDF containing all concepts, basics, architecture, Q&As, and Azure mapping. |

---

## Confidence Map (How Well the Repo Evidences Each Area)

| Component | Confidence | Why |
| :--- | :--- | :--- |
| FastAPI API, Auth, RBAC, RLS, Encryption | **High** | Fully implemented in `backend/app/`, migrations `001`–`012`, tested (`18/18` RLS tests). |
| LangGraph 4-Node Pipeline & LLMGateway | **High** | Implemented in `graph.py`, `nodes/*.py`, `ai/gateway.py`, `ai/client.py`; live tested. |
| RAG (`FastEmbed` + `pgvector` + Chunking) | **High** | Implemented in `context/*.py`, `cli.py context eval` (`93.3% Recall@5`). |
| Celery/Redis 5-Queue + At-Most-Once Dispatch | **High** | Implemented in `queue/*.py`, `dispatch/executor.py`, verified in `Step 4R R1–R10`. |
| Notification Ladders & Demo Mode Isolation | **High** | Implemented in `notifications/*.py`, `demo_routes.py`; live SMTP/Slack/Jira verified. |
| Resume Numbers (`91.2%`, `0.85/0.60`, `BM25`, `PyMuPDF/OCR`) | **Low / Absent** | Not present in repo (from earlier hackathon/draft claims); see `05_RESUME_CLAIMS_VERIFICATION.md`. |
