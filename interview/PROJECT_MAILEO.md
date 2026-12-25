# PROJECT ADDENDUM: Maileo (Autonomous AI Email and Workflow Agent)

> Use together with `ANTIGRAVITY_UNIVERSAL_INSTRUCTIONS.md`. Priority: **highest** (flagship project, national hackathon winner). Produce the Core Six files first.

## 1. Resume Claims (treat each as a claim to verify and explain)

1. "Rule-based automations break on unstructured emails; built a **4-node LangGraph multi-agent graph** (**triage, context, action planner, self-healing**) behind a **FastAPI gateway**, triggering **Jira/Slack/Twilio** actions end to end via **n8n** and reaching **91.2% intent and urgency classification accuracy on a 250-scenario validation set**."
2. "LLM-generated API payloads failed schema validation on **13.6%** of first attempts; added a **Pydantic-validated self-healing retry node**, lifting end-to-end schema success from **86.4% to 95.6%**."
3. "Unattended actions were a trust risk and webhooks fired twice; designed a **3-tier confidence router (autoexecute at >=0.85, human approval at 0.60-0.85, clarify below 0.60)** grounded in **hybrid pgvector + BM25 retrieval**, with **Redis locks and idempotency keys** that drop duplicate webhook events."
4. "Attachments and hidden prompt injections were a risk; built a **PyMuPDF/OCR sanitization layer** with **96.5% field match on PDFs** and a **94% injection block rate**, at **3.1-7.5 s latency**, packaged in **Docker**."
5. Achievement: **Winner, AlgosQuest '25** (national, 300+ teams, INR 1,00,000).

## 2. Files and Artifacts to Locate
LangGraph graph definition and **state schema**; each node's prompt and code; conditional-edge functions; retry cap; Pydantic models for payloads; FastAPI routes, request/response models, auth; n8n workflow **JSON exports** and webhook endpoints; Jira/Slack/Twilio payload builders; Redis usage (lock and idempotency code); Postgres schema, pgvector extension setup, embedding model and dimension, index type (HNSW/IVFFlat), BM25 implementation (Postgres full-text? a Python library?), **rank-fusion method**; sanitization module (PyMuPDF, OCR engine such as Tesseract, injection detection logic); Dockerfiles/compose; **the 250-scenario dataset and any evaluation script/results**; tests; logs; prompts; environment templates.

## 3. Questions Antigravity Must Answer From the Code (include in the deep dives)

**Graph and agents**
- What fields are in the LangGraph state? Which node reads/writes which field?
- Exactly how does each node work (prompt, model, temperature, output format)? Is any node pure code rather than an LLM?
- What are the conditional edges? What conditions trigger the self-healing loop? **What is the max retry count and what happens after it?**
- Is this truly "multi-agent" (separate LLM roles) or one LLM called in several graph nodes? Explain honestly.

**Confidence router**
- **How is the confidence score produced?** (LLM self-reported score, token log-probabilities, classifier probability, retrieval similarity, combination?) Is it calibrated? How were 0.85 and 0.60 chosen? Is there evidence (data/plots/tests)?
- What exactly happens at each tier (queue for human approval? message to whom? how is approval captured and resumed?)

**Retrieval**
- What is retrieved (past emails, tickets, docs)? Chunking, embedding model, vector dimension, similarity metric, index type.
- How is BM25 implemented, and how are vector and BM25 scores combined (RRF, weighted sum)? Top-k values? Any reranker?

**Payload validation and retries**
- Pydantic models: fields, validators, which actions have which schema.
- What error information is fed back to the LLM during self-healing? Show the retry prompt.
- Separate clearly: **content retries (self-healing)** vs **delivery retries (HTTP/n8n)**; where each is implemented.

**Idempotency and Redis**
- Idempotency key composition (what is hashed), TTL, Redis command pattern for locks (for example `SET NX PX`), what happens if a lock holder crashes, what happens on duplicate webhook.

**Sanitization and security**
- Which file types are supported, how text is extracted, OCR conditions, how "hidden prompt injection" is detected (rules? classifier? LLM?), what the 94% means (what test set, how many attacks), what gets through, what is done with flagged content.
- How are API keys/webhooks authenticated? Rate limiting? Logging of PII?

**Integration**
- What does FastAPI expose (endpoints) and what does n8n do (which workflows)? Which side owns the Jira/Slack/Twilio calls? How are failures from those services handled?

**Evaluation (very important)**
- Locate or reconstruct how **91.2%**, **13.6% / 86.4%**, **95.6%**, **96.5%**, **94%**, **3.1-7.5 s** and **250 scenarios** were computed. Which script, dataset, labels, runs? Were validation scenarios used while tuning prompts (leakage)? Is accuracy measured for intent only, urgency only, or both jointly?
- If no script/results exist, say so, and provide a **script outline** to reproduce each number.

**Deployment and ops**
- Docker images, services in compose, environment variables (names only), health checks, logging, how the system is started locally.

## 4. Project-Specific Content to Include
- **Sequence diagrams**: (a) happy path "email → triage → context → plan → validate → route → execute"; (b) schema failure + self-healing; (c) duplicate webhook suppression; (d) prompt-injection attachment path.
- **Worked example**: take one realistic email (for example "Server down, customers can't log in, please create a ticket and alert the on-call") and trace the state at every node with example JSON.
- **Comparison table**: Maileo vs rule-based automation vs a single-prompt LLM call.
- **Azure mapping** (file 12): LangGraph → Agent Framework workflow; pgvector + BM25 → Azure AI Search hybrid; n8n → Functions/Data Factory/Logic Apps; Redis → Azure Cache for Redis; sanitization → Azure AI Content Safety / Document Intelligence; eval harness → Foundry Evaluations; tracing → Foundry/OpenTelemetry.
- **Interview traps to prepare**: "Is it really multi-agent?", "How do you know 91.2% is good?", "Is 94% injection blocking enough?", "What stops infinite retries?", "How was the confidence threshold chosen?", "What if the LLM provider is down?", "How do you handle PII in emails?"
- **Prior interview feedback to address in Q&A** (the AI round): the user answered "retries and API payload handling" and "RAG/embedding vs chunking" weakly. Include strong model answers for both, grounded in the code.

## 5. Output Reminder
Create `INTERVIEW_PREP/` and follow the file list and order in the universal instructions. Core Six first. Do not modify project source or expose secrets.
