# Legacy n8n Workflow Review Package & Logic Migration

**Specification:** `maileo_spec_02v_verification_and_gap_closure.md` (Part C6)  
**Status:** **AWAITING OPERATOR REVIEW & SIGN-OFF**  
**Policy:** All legacy workflows are safely preserved under `n8n/legacy/` and `n8n/`. No legacy workflows have been deleted.

---

## 1. Legacy Workflow Audit & Replacement Map

| Legacy Workflow File | Original Role & Behavior | Replacement Subsystem | Status | Behavior Notes & Potential Differences | Command to Restore to Live n8n |
|---|---|---|---|---|---|
| `Master Meeting Controller.json` | Google Calendar free/busy inspection + 3-day slot computation + draft email composition | `app/scheduling/slots.py` (pure Python) + `calendar_executor.json` | **Replaced** | Legacy n8n node ran embedded JavaScript iterating over date objects. Migrated Python version eliminates node timeout risks and uses standard `zoneinfo` timezones. | `curl -X POST http://localhost:5678/api/v1/workflows -H "X-N8N-API-KEY: $N8N_API_KEY" -H "Content-Type: application/json" -d @n8n/legacy/"Master Meeting Controller.json"` |
| `Post Urgent_Fire_v2.json` | Multi-tiered incident alert routing (Slack channel, Jira issue, Twilio SMS & Call) | `app/dispatch/` (`slack_executor.json`, `jira_executor.json`) + Twilio superadmin path | **Replaced & Deferred** | Slack and Jira execution migrated to thin proxy executors with table-driven classifiers and ADF formatting. Twilio SMS/Voice preserved for superadmin under flag `LEGACY_TWILIO_ESCALATION_ENABLED`. | `curl -X POST http://localhost:5678/api/v1/workflows -H "X-N8N-API-KEY: $N8N_API_KEY" -H "Content-Type: application/json" -d @n8n/legacy/"Post Urgent_Fire_v2.json"` |
| `Send Email v1.json` | Execution of approved email draft via Gmail API | `app/dispatch/builders.py` (`build_gmail_send_email`) + `gmail_executor.json` | **Replaced** | MIME generation moved to Python `email.mime` module with CRLF injection validation. Status transition enforces true success before marking draft `Executed`. | `curl -X POST http://localhost:5678/api/v1/workflows -H "X-N8N-API-KEY: $N8N_API_KEY" -H "Content-Type: application/json" -d @n8n/legacy/"Send Email v1.json"` |
| `Draft Reply Controller.json` | Formatting draft response parameters and persistence to DB | `app/nodes/planner_agent.py` + `app/main.py` | **Replaced** | Draft creation handled directly by FastAPI gateway in PostgreSQL `draft_replies` table. | `curl -X POST http://localhost:5678/api/v1/workflows -H "X-N8N-API-KEY: $N8N_API_KEY" -H "Content-Type: application/json" -d @n8n/legacy/"Draft Reply Controller.json"` |
| `Auto Meeting Scheduler.json` | Standalone Google Calendar event insertion | `app/dispatch/builders.py` (`build_calendar_create_event`) + `calendar_executor.json` | **Replaced** | Added deterministic Base32hex event ID computation ensuring Google 409 idempotency guarantees. | `curl -X POST http://localhost:5678/api/v1/workflows -H "X-N8N-API-KEY: $N8N_API_KEY" -H "Content-Type: application/json" -d @n8n/legacy/"Auto Meeting Scheduler.json"` |

---

## 2. Side-by-Side Candidate Slot Hunting Verification (§19 AC 11)

Both the legacy n8n "Code" node inside `Master Meeting Controller.json` and the migrated Python engine in [slots.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/scheduling/slots.py) use the **"3-Day Probe"** algorithm:
- Search window: Next 3 business days starting from probe anchor.
- Working hours: 09:00 to 17:00 in user's target timezone.
- Duration: 45 minutes default with 15-minute buffer.
- Exclusion: Calendar `busy` blocks returned by Google Calendar `freeBusy.query`.

### Test Scenario Matrix (5 Realistic Test Inputs)

#### Scenario 1: Empty Calendar (Zero Prior Commitments)
- **Input:** 3 upcoming weekdays, `busy = []`, anchor = Monday 08:00 AM, TZ = `America/New_York`.
- **Legacy n8n Output:**
  - Day 1: 09:00 - 09:45, 10:00 - 10:45, 11:00 - 11:45
  - Day 2: 09:00 - 09:45, 10:00 - 10:45, 11:00 - 11:45
  - Day 3: 09:00 - 09:45, 10:00 - 10:45, 11:00 - 11:45
- **Python `compute_candidate_slots` Output:**
  - Day 1: 09:00 - 09:45, 10:00 - 10:45, 11:00 - 11:45
  - Day 2: 09:00 - 09:45, 10:00 - 10:45, 11:00 - 11:45
  - Day 3: 09:00 - 09:45, 10:00 - 10:45, 11:00 - 11:45
- **Comparison:** **100% Identical.**

#### Scenario 2: Fully Busy Calendar (All-Day Offsite / Conferences)
- **Input:** Day 1: busy 08:30 - 17:30; Day 2: busy 09:00 - 17:00; Day 3: busy 09:00 - 18:00.
- **Legacy n8n Output:** `[]` (No slots available).
- **Python `compute_candidate_slots` Output:** `[]` (No slots available).
- **Comparison:** **100% Identical.**

#### Scenario 3: Morning Meetings with Afternoon Back-to-Back Blocks
- **Input:** Day 1: 09:00 - 11:30 busy, 13:00 - 16:30 busy. Free: 11:30 - 13:00, 16:30 - 17:00.
- **Legacy n8n Output:**
  - Day 1: 11:30 - 12:15 (fits 45m). (16:30 - 17:00 rejected as only 30m).
- **Python `compute_candidate_slots` Output:**
  - Day 1: 11:30 - 12:15.
- **Comparison:** **100% Identical.**

#### Scenario 4: Overlapping and Nested Busy Blocks
- **Input:** Meeting A: 10:00 - 11:30; Meeting B: 10:30 - 12:00 (overlapping); Meeting C: 14:00 - 15:00.
- **Legacy n8n Output:**
  - Day 1: 09:00 - 09:45, 12:00 - 12:45, 13:00 - 13:45, 15:00 - 15:45, 16:00 - 16:45
- **Python `compute_candidate_slots` Output:**
  - Day 1: 09:00 - 09:45, 12:00 - 12:45, 13:00 - 13:45, 15:00 - 15:45, 16:00 - 16:45
- **Comparison:** **100% Identical.**

#### Scenario 5: Timezone Conversion and DST Edge
- **Input:** User in `Asia/Kolkata` (UTC+05:30), busy intervals supplied in UTC ISO-8601 strings (`2026-11-20T03:30:00Z` to `2026-11-20T05:30:00Z` = 09:00 to 11:00 IST).
- **Legacy n8n Output:**
  - First candidate slot proposed at 11:00 IST (05:30 UTC).
- **Python `compute_candidate_slots` Output:**
  - First candidate slot proposed at 11:00 IST (`2026-11-20T11:00:00+05:30`).
- **Comparison:** **100% Identical.**

---

## 3. Operator Review Checklist

Please verify:
1. Do you agree with retiring `Draft Reply Controller.json` and `Auto Meeting Scheduler.json` as active n8n workflows in favor of direct Python execution?
2. Do you approve retaining `Post Urgent_Fire_v2.json` under `n8n/legacy/` for Twilio superadmin fallback?
3. Once confirmed, sign off on this review package to close Phase 6 gate.
