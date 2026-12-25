# LLM Call Inventory (Spec 03b §3)

**Generated:** 2026-11-19  
**Repository:** Maileo AI Email Solution

This document inventories all LLM call sites in the application before migration to the unified `LLMClient` abstraction.

---

## 1. Call Site 1: Email Classification (`classifier_agent`)

- **File and Function:** `backend/app/nodes/classifier_agent.py` :: `process_classification(state: GraphState)`
- **Task Identifier:** `classify`
- **Current Provider & Model:** Groq API (`llama-3.3-70b-versatile` via `langchain_groq.ChatGroq`)
- **Parameters:**
  - `temperature`: 0.0
  - `max_tokens`: Default provider context limit
- **Prompt Location:** Embedded inline template in `classifier_agent.py:21-50`
- **Approximate Input Size:** 1,000 – 4,000 characters (Email subject, body, attachment summary, user context)
- **Expected Output Shape:**
  ```json
  {
    "category": "Urgent_Fire | Scheduling | Action_Required | FYI_Read | Cold_Outreach",
    "urgency_score": 0-100,
    "short_summary": "One sentence actionable summary."
  }
  ```
- **Output Parsing:** Regex outermost bracket search `(\{.*\})`, followed by `json.loads` or `ast.literal_eval`, followed by category normalization heuristics.
- **Existing Fallback Behavior:** On exception, returns static default: `category="FYI_Read"`, `urgency_score=3`, `short_summary="System Alert: AI communication issue (...)"`.
- **Rule-Based Fallback Capabilities & Limits:**
  - *Can decide:* Keyword scan for urgent terms ("outage", "emergency", "down") to assign elevated score; defaults to informational `FYI_Read`.
  - *Cannot decide:* Nuanced sentiment, multi-meeting date resolution, complex email intent, or context-driven prioritization.

---

## 2. Call Site 2: Action & Draft Planning (`planner_agent`)

- **File and Function:** `backend/app/nodes/planner_agent.py` :: `process_planner(state: GraphState)`
- **Task Identifier:** `plan`
- **Current Provider & Model:** Groq API (Chat completions via `requests.post` or LangChain Groq)
- **Parameters:**
  - `temperature`: 0.1
  - `max_tokens`: 1024
- **Prompt Location:** Embedded inline f-string in `planner_agent.py:33-85`
- **Approximate Input Size:** 1,500 – 6,000 characters (Subject, body, category, authoritatively injected urgency, historical context, user preferences)
- **Expected Output Shape:**
  ```json
  {
    "action": "trigger_incident | propose_times | draft_task | archive_or_notify | spam_filter",
    "status": "pending | escalated",
    "suggested_draft": "Email reply string",
    "intelligence_reasoning": "Rationale string",
    "payload": {
      "summary": "...",
      "card_id": "...",
      "analysis": {...},
      "mail": {...},
      "alert": {...},
      "draft_message": {...},
      "event": {...},
      "jira": {...}
    }
  }
  ```
- **Output Parsing:** JSON parsing with markdown codeblock strip (`re.sub(r"```json|```", "", ...)`).
- **Existing Fallback Behavior:** On Groq exception or empty result, builds rule-based `command_package` mapped directly from classifier category, generating blank or template draft.
- **Rule-Based Fallback Capabilities & Limits:**
  - *Can decide:* Maps `Urgent_Fire` to `trigger_incident` / `escalated`, `Scheduling` to `propose_times`, `Action_Required` to `draft_task`.
  - *Cannot decide:* Contextual reply text generation (leaves draft blank or boilerplate), calendar slot extraction from email body, or incident entity classification.

---

## 3. Migration Plan to `LLMClient`

Both call sites will be migrated to:
```python
result = await llm_client.complete_json(
    task=task,
    system=system_prompt,
    user=redacted_user_prompt,
    schema=TargetSchema,
    org_id=org_id,
    user_id=user_id,
    request_id=request_id,
    prompt_version=prompt_version
)
```
Direct SDK calls to `langchain_groq`, `requests.post("https://api.groq.com/...")`, or Google Gemini in business logic are removed.
