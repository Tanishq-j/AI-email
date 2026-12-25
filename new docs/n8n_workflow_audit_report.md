# n8n Workflow Audit Report - Business Logic Identification

**Date:** October 31, 2026
**Purpose:** Identify business logic in n8n workflows that should move to Python per Spec 01

---

## Audit Summary

Per Spec 01, n8n should be a "thin executor" with no business logic. All decisions (routing, scheduling logic, urgency handling) must happen in Python/LangGraph.

---

## Workflow 1: Master Meeting Controller.json

**Purpose:** Calendar meeting slot hunting and booking

### Business Logic Found in n8n:

1. **Free/Busy Slot Calculation (BRANCH 1)**
   - **Location:** Google Calendar node with "FreeBusy" operation
   - **Business Logic:** Determines available time slots by querying Google Calendar
   - **Should Move To:** Python's researcher_agent or a new calendar_agent
   - **Rationale:** The decision of which slots to propose is business logic, not just API execution

2. **Draft Content Generation (Code Node "Gen Cancel Draft")**
   - **Location:** JavaScript code node
   - **Business Logic:** Generates cancellation email content with user signature
   - **Should Move To:** Python's planner_agent
   - **Rationale:** Email content generation is part of the AI drafting process

3. **Meeting Scheduling Logic (Switch Node)**
   - **Location:** Action Switch checking `current_action`
   - **Business Logic:** Branches based on "propose_times", "confirm", "cancel"
   - **Should Move To:** Python dispatcher
   - **Rationale:** Routing decisions should be in Python

### Required Changes:
- Move Google Calendar free/busy query to Python
- Move slot selection logic to Python
- Move draft generation to Python
- Keep only the actual calendar event creation in n8n (thin executor)

---

## Workflow 2: Post Urgent_Fire_v2.json

**Purpose:** Tiered incident escalation (Slack, Twilio, Jira)

### Business Logic Found in n8n:

1. **Urgency-Based Routing (Switch Node)**
   - **Location:** Status Switch checking urgency score ranges
   - **Business Logic:** Routes to different escalation tiers based on urgency_score:
     - Tier 1 (30%): Slack notification
     - Tier 2 (60%): Slack @on-call
     - Tier 3 (78%): Slack + Twilio SMS + Jira
     - Tier 4 (92%): Slack @channel + Twilio Voice + Emergency Jira
   - **Should Move To:** Python's classifier_agent already sets urgency, but routing decision should be in dispatcher
   - **Rationale:** Tier selection is business logic

2. **Jira Ticket Priority Mapping**
   - **Location:** Jira node priority field
   - **Business Logic:** Maps urgency tiers to Jira priorities
   - **Should Move To:** Python dispatcher
   - **Rationale:** Priority mapping is business logic

### Required Changes:
- Move tier routing logic to Python dispatcher
- Move Jira priority mapping to Python
- Keep only the actual API calls (Slack post, Twilio SMS/voice, Jira create) in n8n

---

## Workflow 3: Draft Execution.json

**Purpose:** Send approved email drafts via Gmail

### Business Logic Found in n8n:

**None Identified** - This workflow is already a thin executor:
- Receives draft content
- Sends via Gmail node
- Returns result

**Status:** ✅ Compliant with Spec 01 - No changes needed

---

## Workflow 4: Vision Main Automation - FINAL FIX (3).json

**Purpose:** Gmail trigger with Gemini Vision document analysis

### Business Logic Found in n8n:

1. **Attachment Processing Decision**
   - **Location:** IF node checking for attachments
   - **Business Logic:** Decides whether to call Gemini Vision based on attachment presence
   - **Should Move To:** Python dispatcher
   - **Rationale:** Conditional logic is business decision

2. **Vision Analysis Triggering**
   - **Location:** Gemini Vision node
   - **Business Logic:** Triggers vision analysis on attachments
   - **Should Move To:** Python (or keep in n8n if it's just API execution)
   - **Rationale:** The decision to analyze is business logic, the analysis itself is API call

### Required Changes:
- Move attachment detection logic to Python
- Keep Gemini Vision API call in n8n (just API execution)

---

## Workflow 5: Migration Workflow.json

**Purpose:** Batch ingestion of historical Gmail messages

### Business Logic Found in n8n:

1. **Email Format Normalization (Code Node)**
   - **Location:** JavaScript code node
   - **Business Logic:** Normalizes email format between Gmail's "Simplified" and "Complete" formats
   - **Should Move To:** Python dispatcher
   - **Rationale:** Data transformation is business logic

2. **Batch Size Limiting**
   - **Location:** Fetch Gmail node with limit of 50
   - **Business Logic:** Decides how many emails to migrate
   - **Should Move To:** Python
   - **Rationale:** Batch size decision is business logic

### Required Changes:
- Move email normalization to Python
- Move batch size logic to Python
- Keep Gmail API calls in n8n

---

## Summary of Required Workflow Redesigns

| Workflow | Business Logic to Move to Python | Keep in n8n (Thin Executor) |
|----------|----------------------------------|------------------------------|
| Master Meeting Controller | Free/busy slot calculation, slot selection, draft generation | Google Calendar event creation |
| Post Urgent_Fire_v2 | Tier routing logic, Jira priority mapping | Slack post, Twilio SMS/voice, Jira create |
| Draft Execution | None (already compliant) | Gmail send |
| Vision Main Automation | Attachment detection logic | Gemini Vision API call |
| Migration Workflow | Email normalization, batch size logic | Gmail fetch |

---

## Next Steps

1. Implement calendar_agent.py in Python for free/busy slot calculation
2. Update dispatcher.py to handle tier routing for Urgent_Fire
3. Redesign n8n workflows to remove business logic nodes
4. Implement idempotency check in all EXECUTE workflows
