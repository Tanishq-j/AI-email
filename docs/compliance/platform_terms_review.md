# Platform Terms Review: Ingestion, Storage & AI Usage

**Date:** November 20, 2026  
**Document Purpose:** Compliance and Terms Verification for Maileo Context Store (Specs 04, 05, and 05V).  
**Legal Notice:** This document summarizes factual developer policies, API documentation, and terms of service clauses. It does not constitute formal legal advice.

---

## 1. Slack Developer Policy & API Terms of Service

- **Sources:**
  - [Slack API Terms of Service](https://slack.com/terms-of-service/api) (Updated: May 2025)
  - [Slack Developer Policy](https://api.slack.com/developer-policy) (Updated: 2025)
- **Applicable Sections:**
  - Section 2 ("API Access & Usage Limits")
  - Section 4 ("Data Retention, Storage, and Security")
  - Section 4.3 ("AI and Machine Learning Restrictions")

### Key Requirements & Constraints
1. **Minimum Necessary Use & Retention:**
   - Developers must limit data collection and storage strictly to what is directly required to fulfill user-facing features within the active Slack workspace.
   - Bulk export or persistent archival of communications across teams without operational necessity is prohibited.
2. **Prohibition on General LLM/AI Training:**
   - Customer message data and workspace communications may not be used to train or fine-tune general large language models (LLMs) or foundation models.
3. **Third-Party Data Access Restrictions:**
   - When accessing communications via Real-Time or Search endpoints, third-party apps may not create persistent searchable long-term replicas, secondary archives, or centralized databases of another organization's Slack workspace communications.
4. **Explicit Administrative Consent:**
   - Ingestion of channel communications requires explicit opt-in and consent from an authorized workspace administrator (Owner/Admin).
5. **App Uninstallation & Revocation:**
   - Subscriptions to `app_uninstalled` and `tokens_revoked` events are mandatory. Upon receiving either event, all stored workspace context must be purged immediately.

### Proposed Maileo Slack Mode
- **Default Mode:** `transient`.
- **Implementation:** No Slack message content is ever written to PostgreSQL or Redis. During email action processing, the worker fetches at most 15 recent messages from at most 2 opted-in channels into ephemeral worker process memory (in-memory cache TTL 5 minutes) and passes them as untrusted context with citations to the model.
- **`stored` Mode Status:** Strictly disabled unless explicitly approved in writing by the operator below.

---

## 2. Atlassian Developer Terms & Acceptable Use Policy

- **Sources:**
  - [Atlassian Developer Terms](https://developer.atlassian.com/platform/marketplace/atlassian-developer-terms/) (Updated: October 2024)
  - [Atlassian Acceptable Use Policy](https://www.atlassian.com/legal/acceptable-use-policy)
- **Applicable Sections:**
  - Section 3 ("Data Use and Privacy")
  - Section 4 ("Security and Retention")
  - Section 4.2 ("Data Deletion Upon Termination")

### Key Requirements & Constraints
1. **Scope and Customer Separation:**
   - Requires minimal necessary OAuth scopes (`read:jira-work`, `manage:jira-webhook`).
   - Customer Jira data (issues, comments, project metadata) must remain isolated to the specific installing tenant. Cross-organization pooling or aggregation is prohibited.
2. **Data Retention & Disconnection Purge:**
   - All customer data must be purged upon app uninstallation or tenant disconnection within 30 days.
   - Dynamic webhooks registered via Jira REST API (`POST /rest/api/3/webhook`) expire automatically after 30 days and must be renewed (`PUT /rest/api/3/webhook/refresh`) or deleted upon disconnection.
3. **AI & Model Training:**
   - Customer Jira data cannot be used to train models across organizational boundaries or benefit third-party tenants.

### Proposed Maileo Jira Mode
- **Mode:** `stored`.
- **Implementation:** Issues and comments from explicitly opted-in projects are encrypted at rest with MultiFernet, indexed with pgvector, and retained for 30 days (`CONTEXT_RETENTION_DAYS=30`). Disconnecting Jira immediately deletes all associated context documents and chunks.

---

## 3. Google API Services User Data Policy (Gmail)

- **Sources:**
  - [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy) (Updated: December 2024)
  - [Gmail API Additional Terms](https://developers.google.com/gmail/api/auth/about-auth)
- **Applicable Sections:**
  - "Limited Use Requirements" (Restricted Scopes: `gmail.readonly`, `gmail.modify`)
  - "Prohibited Uses"
  - "Human Review Restrictions"

### Key Requirements & Constraints
1. **Limited Use Requirements:**
   - Access to Gmail data via restricted scopes is strictly subject to the Limited Use requirements.
2. **Permitted Use:**
   - Data may only be used to provide or improve user-facing email productivity features that are prominent in the application's user interface.
3. **Prohibited Uses:**
   - Transferring or selling user data to third parties.
   - Using user data to serve advertisements or train generalized artificial intelligence and/or machine learning models.
4. **Human Review Restrictions:**
   - Humans are not permitted to read user email data unless explicit user consent is obtained for specific messages (e.g., support debugging), it is necessary for security purposes, or aggregated/anonymized for internal operations.

### Proposed Maileo Gmail Mode
- **Mode:** `stored` (Private to the individual user).
- **Implementation:** Ingested email context is tagged `visibility='private_user'` and is strictly visible only to the mailbox owner. A prominent user toggle ("Use my email history as context") defaults to ON, and disabling it immediately purges all indexed email context for that user. 30-day retention purge enforced.

---

## 4. STOP 2: Operator Decisions & Approvals

The operator must record approvals for the modes below:

| Platform | Evaluated Mode | Retention | Consent Mechanism | Operator Decision |
| :--- | :--- | :--- | :--- | :--- |
| **Slack** | `transient` (Default) | In-memory only (TTL 5 min; 0 days persisted) | Org Admin/Owner per-channel opt-in | **[PENDING OPERATOR SIGN-OFF]** |
| **Jira** | `stored` | 30 days (MultiFernet encrypted) | Org Admin/Owner per-project opt-in | **[PENDING OPERATOR SIGN-OFF]** |
| **Gmail** | `stored` | 30 days (MultiFernet encrypted; private to user) | Individual user toggle + Org consent | **[PENDING OPERATOR SIGN-OFF]** |

*Operator Signature / Confirmation:* ____________________  
*Date:* ____________________
