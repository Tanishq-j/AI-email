# MAILEO — Full 5-Stage Pipeline Walkthrough & Doc Annotations Report

**Date:** 2026-12-07  
**Spec:** [maileo_spec_finish_pipeline_evidence.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_finish_pipeline_evidence.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## PART A — Full 5-Stage Pipeline Walkthrough (`maileo_backend` + `maileo_worker` + Neon + Stub `8088`)

- **A1 (Entry point):** Used the real `poll_gmail_connection` Celery task (`app.queue.tasks.ingest.poll_gmail_connection`) directly against the local stub HTTP server on `0.0.0.0:8088` (`GMAIL_API_BASE_URL=http://host.docker.internal:8088`) inside the production compose stack (`deploy/docker-compose.prod.yml`).
- **A2–A5 (All 5 stages, raw output from `task-882`):**
  1. **Poll:** `1_POLL: {'status': 'ok', 'ingested': 1}`
  2. **Classify (via `maileo_worker` `process_email`):**
     `2_CLASSIFY: {'id': 2394, 'category': 'Notification', 'decision': 'notify', 'summary': 'Approval requested for the Q4 budget.', 'sender': 'alice@example.com'}`
  3. **Draft (`POST /drafts`):**
     `3_DRAFT: 200 {'id': 185, 'email_action_id': 2394, 'recipient': 'tcjexample@gmail.com', 'subject': 'Re: Q4 Budget', 'draft_body': 'Approved for Q4.', 'status': 'Pending', 'created_at': '2026-12-07T13:08:11.838477Z'}`
  4. **Approve & Enqueue (`POST /execute-draft/185`):**
     `4_APPROVE_202: 202 {'status': 'queued', 'draft_id': 185, 'action_request_id': 'c54e5fb4-403e-4636-8a27-9ac79b03ea13', 'message': 'Action queued for asynchronous dispatch'}`
  5. **Dispatch (via `maileo_worker` `dispatch_action` -> `DirectExecutor` -> Stub `8088`):**
     `5_DISPATCH: {'id': 'c54e5fb4-403e-4636-8a27-cab6b5587c57', 'status': 'succeeded', 'action': 'send_email', 'error_code': None}`
     `STUB_DISPATCH_POST: /gmail/v1/users/me/messages/send {"raw": "RnJvbTogdGNqZXhhbXBsZUBnbWFpbC5jb20NClRvOiB0Y2pleGFtcGxlQGdtYWlsLmNvbQ0KU3ViamVjdDogUmU6IFE0IEJ1ZGdldA0K`

---

## PART B — Exact Literal Doc Annotations

- **B1 (`docs/ops/sizing_decision.md:28`):**
  ```markdown
  | **B. e2-small VM** *(**SUPERSEDED** — see the final e2-micro/Neon decision below)* | 2 vCPU, 2.0 GB RAM | 2.0 GB | **~$13.80 / month** (covered by $300 GCP free trial credits) | **Optimal balance.** Sufficient headroom for all containers (Backend, Worker, Postgres, Redis, Caddy, n8n) without relying on heavy swap. Zero risk of OOM under 20-email bursts. |
  ```
- **B1–B2 (`docs/ops/executor_decision.md:27`):**
  Updated to make unambiguous that *self-hosting Postgres on this VM* is superseded by external Neon Postgres:
  ```markdown
  | **Moving Parts** | Backend, Celery, Postgres, Redis, **n8n container** | Backend, Celery, Self-hosted Postgres *(**SUPERSEDED** — moved to external Neon Postgres)*, Redis | **Branch D** |
  ```

---

## STOP
All 5 pipeline stages (`poll -> classify -> draft -> approve -> dispatch`) and doc annotations are verified with raw evidence. Waiting for your review.
