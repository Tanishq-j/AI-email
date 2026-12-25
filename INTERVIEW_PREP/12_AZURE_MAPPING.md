# 12 — Azure & Microsoft Ecosystem Mapping (for AZ4C)

> **30-Second Summary:** Maps every Maileo component to its exact Microsoft / Azure equivalent (Agent Framework, Azure AI Search, Key Vault, Service Bus / Functions, Azure AI Foundry Evaluations & Tracing) so you can speak AZ4C's language fluently.

---

## 1. Component-by-Component Mapping

| Maileo Component (Current) | Azure / Microsoft Equivalent | What Improves on Azure | What Gets Harder / Watch-Outs |
| :--- | :--- | :--- | :--- |
| **LangGraph 4-Node Graph** (`graph.py`) | **Microsoft Agent Framework Workflows** | Native Azure enterprise connectors, built-in checkpointing & human-in-the-loop approvals. | Learning curve / SDK churn vs LangGraph's simple `TypedDict` state. |
| **`pgvector` + Recency/Jira Boost** (`retrieval.py`) | **Azure AI Search (Hybrid Vector + BM25 + Semantic Ranker)** | True RRF hybrid search (vector + BM25) out of the box + security-trimming filters. | Higher monthly cost than `pgvector` inside Neon/Azure Postgres. |
| **FastEmbed (`bge-small-en-v1.5`)** | **Azure OpenAI Embeddings** (`text-embedding-3-small`) or local ONNX | Managed scaling, multilingual support, zero worker RAM overhead. | Network latency + per-token API cost vs $0 offline ONNX. |
| **`LLMGateway` (Groq/Gemini/OpenRouter)** | **Azure AI Foundry Model Router / Azure OpenAI** | Enterprise data-residency guarantees (no training on tenant data), SLA, unified billing. | Less free-tier flexibility for student prototypes. |
| **`DirectExecutor` / `N8nExecutor`** | **Azure Functions / Logic Apps / Data Factory** | Serverless auto-scaling, managed OAuth connectors for M365/Outlook/Teams/Jira. | Cold starts on Consumption plan unless using Premium/Container Apps. |
| **Celery 5.4 + Redis 7** | **Azure Service Bus** (queues/dead-letter) + **Azure Cache for Redis** (locks/quotas) | Native dead-letter queues, sessions (per-tenant ordering), and geo-replication. | Higher infra complexity than single Redis container in dev. |
| **`.env` + `MultiFernet` Keys** | **Azure Key Vault + Managed Identity** | Zero static secrets on VMs; automatic secret rotation and RBAC audit. | Requires Azure AD / Entra ID setup locally (`DefaultAzureCredential`). |
| **`pypdf` Attachment Extraction** | **Azure AI Document Intelligence** + **Azure AI Content Safety** | Handles scanned PDFs/OCR, tables, and prompt-injection / jailbreak detection. | Per-page cost + external network hop. |
| **Custom `context eval` & `REQLOG`** | **Azure AI Foundry Evaluations** + **OpenTelemetry / Application Insights** | End-to-end distributed traces (`API → Queue → LLM`), groundedness & safety metrics in CI. | Instrumentation overhead if not sampled in high-volume paths. |

---

## 2. How Maileo Demonstrates AZ4C's JD Bullets
1. **Agents on Governed Data:** Maileo enforces `FORCE ROW LEVEL SECURITY` (`maileo_app`), `private_user` vs `org` visibility, `transient` Slack mode, and Fernet encryption—the exact governance mindset AZ4C needs on **Microsoft Fabric / Azure**.
2. **Production Pipelines & Retries:** `SKIP LOCKED` polling, 5-tier priority queues, per-org fairness caps, and at-most-once `dispatched -> outcome_unknown` recovery show real distributed-systems engineering.
3. **Evaluations & Safety:** `context eval` (`Recall@5` + `0` privacy leaks), Pydantic output validation, degraded-mode safety downgrade, and human approval gates align directly with **Azure AI Foundry** best practices.
