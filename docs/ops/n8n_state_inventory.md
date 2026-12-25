# n8n State & Workflow Inventory (Spec 07 Part 1)
**Date:** 2026-11-22  
**Status:** Complete  
**Reference:** Spec 07 §2 (Inventory & Legacy Parity Review)

---

## 1. Instance Overview

- **n8n Status:** Service isolated / optional.
- **Workflow Storage:** In-repository templates (`n8n/templates/`) and legacy archives (`n8n/legacy/`).
- **Active Provisioned Workflows:** 0 in production instance (clean state).
- **Credentials:** 0 stale credentials; internal webhook authentication uses header token (`X-Maileo-Secret`).

---

## 2. Repository Workflow Mapping

| Template / File | Purpose | Capability | Database Mapping | State |
| :--- | :--- | :--- | :--- | :--- |
| `n8n/templates/gmail_send_email.json` | Thin HTTP proxy for Gmail sending | `gmail` | `provisioned_workflows` | Maintained for Branch N fallback |
| `n8n/templates/calendar_freebusy.json` | Thin HTTP proxy for Calendar query | `calendar` | `provisioned_workflows` | Maintained for Branch N fallback |
| `n8n/templates/calendar_create_event.json` | Thin HTTP proxy for Event creation | `calendar` | `provisioned_workflows` | Maintained for Branch N fallback |
| `n8n/templates/slack_post_message.json` | Thin HTTP proxy for Slack messages | `slack` | `provisioned_workflows` | Maintained for Branch N fallback |
| `n8n/templates/jira_create_issue.json` | Thin HTTP proxy for Jira issue creation | `jira` | `provisioned_workflows` | Maintained for Branch N fallback |
| `n8n/templates/jira_add_comment.json` | Thin HTTP proxy for Jira comments | `jira` | `provisioned_workflows` | Maintained for Branch N fallback |

---

## 3. Legacy Workflows Parity Review

All legacy workflows from initial prototyping have been migrated or retired:

| Legacy Workflow (`n8n/legacy/`) | Original Role | Python / Spec Replacement | Parity Status | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| `Draft Execution.json` | Gmail reply execution | Dispatcher action `gmail:send_email` via `DirectExecutor` / `N8nExecutor` | Full Parity | `test_spec_02_dispatcher.py` |
| `Master Meeting Controller.json` | Slot hunting, calendar scheduling, conflict checks | Pure Python algorithm in `app.scheduling.slots` + `calendar:create_event` | Full Parity | `test_spec_02_slots.py` |
| `Post Urgent_Fire_v2.json` | Multi-channel alert escalation | Spec 02b pluggable notification channel layer (`app.notifications`) | Full Parity | `backend/tests/test_spec_02b_notifications.py` |
| `Vision Main Automation - FINAL FIX (3).json` | Gmail inbox polling and multimodal attachment parsing | `app.ingestion.gmail_poller` + Python document parsers (`pypdf`, `python-docx`) + `app.vision_parser` | Full Parity | `test_spec_02_ingestion.py`, `backend/app/context/routes.py` |
| `Migration Workflow.json` | One-off backfill utility | Retired (one-off script) | Retired | Archived in `n8n/legacy/` |

---

## 4. Attachments & Multimodal Vision Fate

Attachment processing previously handled by the legacy vision workflow now executes natively in Python:
- **Location:** Ingestion service & context upload pipeline (`backend/app/context/routes.py` and `backend/app/vision_parser.py`).
- **Formats:** PDF, DOCX, TXT, MD are extracted with pure-Python parsers.
- **Security:** Content is encrypted immediately upon ingestion before storage in `context_documents` and `context_chunks`. No raw files or tokens reside in n8n.
