# SoMailer AI Email Solution - Comprehensive Technical Architecture & Deployment Guide

## Table of Contents
1. [Executive System Overview](#1-executive-system-overview)
2. [Core Architecture & Event Flow](#2-core-architecture--event-flow)
3. [Infrastructure & Backing Services](#3-infrastructure--backing-services)
4. [Database Schema & Persistence Layer](#4-database-schema--persistence-layer)
5. [The AI Brain: LangGraph Node Deep-Dive](#5-the-ai-brain-langgraph-node-deep-dive)
6. [API Gateway (FastAPI) Reference](#6-api-gateway-fastapi-reference)
7. [Frontend Architecture (React/Vite)](#7-frontend-architecture-reactvite)
8. [Setup & Deployment Guide](#8-setup--deployment-guide)
9. [Operational Troubleshooting & Known Issues](#9-operational-troubleshooting--known-issues)

---

## 1. Executive System Overview

The **SoMailer AI Email Solution** is an advanced, autonomous email intelligence platform built for modern corporate environments. It goes beyond simple email summarization by providing an "Agentic Brain" capable of routing, prioritizing, summarizing, and directly drafting actionable replies.

### Tech Stack Summary
- **Automation / Ingestion:** n8n (handles webhooks, SMTP/IMAP connections, and basic vision processing)
- **API Gateway:** FastAPI (Python 3.10+) serving as the integration glue and HTTP surface.
- **AI Engine:** LangGraph coordinating multiple agents powered by Llama-3.3-70B (via Groq API).
- **Vector / RAG Storage:** PostgreSQL augmented with the `pgvector` extension.
- **State Lock / Cache:** Redis (Alpine).
- **Frontend:** React + Vite utilizing modern UI patterns (Glassmorphism, Dark mode default).

---

## 2. Core Architecture & Event Flow

The system operates strictly on an event-driven basis.

1. **Email Arrival (n8n):** An email arrives. n8n catches the webhook, strips unnecessary HTML, processes any attached images using vision models, and constructs a JSON payload.
2. **Ingest Payload:** The payload is sent via `POST` to FastAPI (`/process-email`).
3. **Graph Invocation:** FastAPI constructs a `GraphState` and invokes the LangGraph.
4. **Agentic Processing:**
    - **Identity Agent:** Resolves sender context (e.g. Is this a manager? An academic?).
    - **Classifier Agent:** Uses Llama-3.3-70B to assign a rigid 0-100 `urgency_score` and a `category` (e.g., `Urgent_Fire`, `Scheduling`).
    - **Researcher Agent:** If the email requires action, it vector-searches past emails (via SentenceTransformers and `pgvector`) to inject historical context.
    - **Planner Agent:** Given all prior context, the LLM constructs an executable JSON `command_package`. This package dictates whether n8n should schedule a meeting, draft a reply, or trigger a Slack/PagerDuty incident.
5. **Database Commit:** The FastAPI server writes the entire state and `command_package` to the PostgreSQL `email_actions` table.
6. **Async Dispatch:** A background task (`dispatch_command`) sends the structured draft back to n8n's master routing webhook for execution or staging.
7. **Frontend Sync:** The React frontend polls or fetches `/process-email` and visually updates the User Dashboard, sorting items by urgency.

---

## 3. Infrastructure & Backing Services

The stateful services are orchestrated via `docker-compose.yml`.

### 3.1 PostgreSQL + pgvector
- **Image:** `ankane/pgvector:v0.5.1`
- **Port:** `5432`
- **Volume:** `postgres_data`
- **Purpose:** 
  - Relational mapping of user profiles, email logs, and draft states.
  - Vector similarity search (`<=>` operator) for the `researcher_agent` to match embeddings.

### 3.2 Redis
- **Image:** `redis:7-alpine`
- **Port:** `6379`
- **Volume:** `redis_data`
- **Purpose:** Distributed locking mechanism. Preventrace conditions (e.g., double-scheduling a calendar event). The API uses a 300-second TTL lock (`lock:mail:{id}`) when updating scheduling slots.

---

## 4. Database Schema & Persistence Layer

The core persistence tables used in the system are defined as follows:

- **`user_profiles`**
  Stores the core identity of the system owner.
  - `id`: Primary Key
  - `name`: User's full name
  - `tone_preference`: (e.g., "Professional", "Casual") used heavily by the Planner.
  - `signature`: E.g., "Best regards, Tanishq"
  - `daily_goal`: Informs the chat assistant of current user focus.

- **`email_actions`**
  The master log of all processed emails.
  - `id`: Primary Key
  - `payload`: JSONB/TEXT containing the entire `command_package`, raw email, and LLM reasoning.
  - `scheduling_status`: Enum (`Pending`, `Confirmed`, `Ignored`)
  - `scheduled_time`: Timestamp for meetings.
  - `google_event_id`: Link to external calendar.
  - `email_received_at`: Used for chronological sorting.

- **`draft_replies`**
  Staging table for generated email replies waiting for human approval.
  - `id`: Primary Key
  - `email_action_id`: Foreign Key to `email_actions`
  - `content`: The LLM-generated email body.
  - `recipient`, `subject`, `type`
  - `status`: (`Pending`, `Executed`)

- **`knowledge_base`**
  Contains vector embeddings.
  - `id`: Primary Key
  - `content`: Text chunks.
  - `embedding`: Vector data generated by `all-MiniLM-L6-v2`.

---

## 5. The AI Brain: LangGraph Node Deep-Dive

The decision engine is located in `backend/app/nodes/`. It utilizes `langgraph` to pass a single `GraphState` dictionary between python functions.

### 5.1 Identity Agent (`identity_agent.py`)
- **Function:** `process_identity(state)`
- **Logic:** Loads a CSV/Dataframe registry of corporate contacts. If the sender matches the user's registered manager, the email is flagged as `Individual`.
- **Signature Logic:** Parses the sender's domain. If it ends in `.edu` or contains "university", the signature is dynamically adapted to "Student", otherwise "Developer".

### 5.2 Classifier Agent (`classifier_agent.py`)
- **Function:** `process_classification(state)`
- **LLM Prompting:** Uses Groq (`llama-3.3-70b-versatile`) with a strict `PromptTemplate`.
- **Urgency Rules:** Must return a score from `0` to `100`.
  - `0-20`: FYI_Read (Newsletters)
  - `41-65`: Action_Required / Scheduling
  - `81-95`: Urgent_Fire (SLA breach, Server down)
- **Category Rules:** `Urgent_Fire`, `Scheduling`, `Action_Required`, `FYI_Read`, `Cold_Outreach`.
- **Resilience:** Features regex extraction to pull valid JSON out of conversational LLM responses. Fallbacks exist to manually scale numbers up if the LLM hallucinated a 1-10 scale.

### 5.3 Researcher Agent (`researcher_agent.py`)
- **Function:** `process_research(state)`
- **Condition:** Only triggered if Category is `Scheduling`, `Action_Required`, or `Urgent_Fire`.
- **Logic:** Uses local CPU embeddings (`sentence-transformers/all-MiniLM-L6-v2`) to convert the email body into a vector. Connects to `pgvector` and performs a Cosine Distance query (`<=>`). Retrieves the top 2 matching historical emails to provide memory to the Planner.

### 5.4 Planner Agent (`planner_agent.py`)
- **Function:** `process_planner(state)`
- **Logic:** The master synthesis node. Takes the urgency score from the Classifier (treating it as immutable) and constructs a complete `command_package`.
- **Output Structure:** The LLM generates a JSON containing:
  - `action`: The n8n routing key (`trigger_incident`, `propose_times`, `archive_or_notify`).
  - `suggested_draft`: A fully written, tone-matched reply ending in the user's signature.
  - `payload.analysis`: Contains `entities` (issue type, routing rules) and the summary.
- **Fail-safes:** If the LLM times out or fails to return valid JSON, a hardcoded rule-based fallback package is generated based on the Classifier's category.

---

## 6. API Gateway (FastAPI) Reference

Located in `backend/app/main.py`.

### Critical Endpoints:
- `POST /process-email`
  - Accepts `EmailInput` (`sender_email`, `subject`, `content`, `attachment_analysis`).
  - Invokes `graph_app.invoke()`.
  - Writes to `email_actions` and spawns `dispatch_command` as a background task.
- `GET /process-email`
  - Fetches the last 50 processed emails. Applies attachment parsing (`vision_parser.py`) for the UI cards.
- `GET/POST/PUT/DELETE /drafts`
  - Manages human-in-the-loop email drafts.
- `POST /execute-draft/{draft_id}`
  - Fires an HTTP POST to `N8N_DRAFT_EXECUTION_URL` triggering the actual sending of the email, then marks the draft as `Executed`.
- `POST /chat-assistant`
  - The conversational Copilot endpoint. Injects the user profile, the current page context, and the **last 10 emails** (ordered newest first) into the Llama 3.3 prompt to answer arbitrary user questions.

---

## 7. Frontend Architecture (React/Vite)

The `frontend/src/components` directory contains the modular architecture of the dashboard.

- **`Dashboard.jsx` & `AutomatedEmailHome.jsx`:** The main aggregation views.
- **`EscalationMonitor.jsx`:** Specifically filters and displays emails where `urgency_score > 65` or category is `Urgent_Fire`.
- **`Drafts.jsx`:** The Human-in-the-Loop staging area. Users review the Planner's `suggested_draft`, edit it, and click Approve to hit the `/execute-draft` endpoint.
- **`PersonalSpace.jsx` / `AssistantWidget.jsx`:** Interfaces for the `/chat-assistant` API. Allows natural language queries like "Did my boss email me about the server?"
- **`Analytics.jsx`:** Visualizes the breakdown of processed emails by category.
- **`VisionArchive.jsx`:** Renders parsed image/attachment metadata provided by n8n.

---

## 8. Setup & Deployment Guide

### Prerequisites
- Docker & Docker Compose
- Node.js (v18+)
- Python 3.10+
- Groq API Key

### Configuration (`.env` setup)

**`backend/.env`:**
```env
DATABASE_URL="postgresql://user:password@localhost:5432/email_intelligence"
REDIS_URL="redis://localhost:6379/0"
GROQ_API_KEY="gsk_your_key_here"
N8N_DRAFT_EXECUTION_URL="http://localhost:5678/webhook/execute-draft"
```

**`frontend/.env`:**
```env
VITE_API_BASE_URL="http://localhost:8000"
```

### Running the System
A Windows batch script (`start_project.bat`) manages the entire lifecycle:
1. `docker compose up -d`
2. `docker start n8ncontainer`
3. Spawns FastAPI via `uvicorn app.main:app`
4. Spawns Vite via `npm run dev`

For Linux/Production, use standard Daemon supervisors (Systemd, PM2, or Kubernetes Deployments) mimicking the above workflow.

---

## 9. Operational Troubleshooting & Known Issues

This section is vital for deployment engineers running this in production.

### 9.1 The "Hardcoded Localhost" Issue
**Symptom:** The frontend UI fails to load emails or drafts when deployed to a remote server, returning `ERR_CONNECTION_REFUSED`.
**Cause:** During rapid prototyping, several React components (such as `App.jsx`, `PersonalSpace.jsx`, `EscalationMonitor.jsx`, and `Drafts.jsx`) were hardcoded to hit `http://localhost:8000` instead of reading `import.meta.env.VITE_API_BASE_URL`.
**Resolution:** Search the `frontend/src/` directory for `http://localhost:8000` and replace it with backtick template literals utilizing the Vite environment variable.

### 9.2 pgvector Missing Operator Errors
**Symptom:** The `researcher_agent` crashes with `operator does not exist: vector <=> vector`.
**Cause:** The database was initialized without the `pgvector` extension.
**Resolution:** Ensure you are using the `ankane/pgvector` docker image. If connecting to a managed DB (like AWS RDS), you must manually run `CREATE EXTENSION IF NOT EXISTS vector;` via `psql`.

### 9.3 n8n Webhook Reachability
**Symptom:** Drafts are approved in the UI but never sent.
**Cause:** FastAPI cannot reach the `N8N_DRAFT_EXECUTION_URL`. If n8n is running in a Docker bridge network and FastAPI is running on the host, `localhost` points to different loopbacks.
**Resolution:** Update `N8N_DRAFT_EXECUTION_URL` to use the host's LAN IP or `http://host.docker.internal:5678`.

### 9.4 LangGraph Timeout / Fallbacks
**Symptom:** All emails are categorized correctly but the drafts are empty and action is set to generic fallback strings.
**Cause:** The Groq API rate limit was hit, or the prompt timed out. The `planner_agent.py` catches this and defaults to rule-based mapping.
**Resolution:** Check the `requests.log` and FastAPI console for Groq Error `429 Too Many Requests`. Consider upgrading the Groq tier.

---

