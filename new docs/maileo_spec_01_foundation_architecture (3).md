# MAILEO — SPEC 01: Foundation Architecture
## Multi-Tenancy & Identity Model, Per-Tenant Credential Broker, and the Python ↔ n8n Action Contract

**Audience:** Antigravity coding agent, working against the existing `AI-Email-Solution` repository (backend = FastAPI/LangGraph/Postgres, integrations = n8n, frontend = React 19).

**Purpose of this document:** This is the FIRST foundation-layer spec for rebuilding Maileo into a production-grade, multi-tenant system. It defines three things that every later feature (Jira, Notion, Outlook, Teams integrations; proactive monitoring; confidence routing refinements; frontend auth) will be built on top of:
1. The tenancy & identity data model (organizations, users, auth).
2. The per-tenant credential broker (how OAuth credentials for 5+ external platforms are stored, refreshed, and provisioned into n8n per request).
3. The formal contract between the Python/LangGraph backend and n8n, which ends the current "split-brain" problem by making n8n a thin, dumb executor instead of a second orchestrator.

**Explicitly out of scope for this spec** (will be separate follow-up specs): the actual OAuth "connect your Slack/Jira/etc." UI flows in the frontend, the specific LangGraph node changes needed to consume the new contract, and the individual n8n workflow redesigns for each of the 5 non-Gmail platforms. This spec only establishes the foundation those will sit on.

**Decisions locked in for this spec (do not re-litigate these during implementation):**
- Dashboard login is **Google OAuth sign-in only** — no password-based auth, no password reset flows to build.
- OAuth token encryption at rest uses a **simple application-level symmetric key** (Python `cryptography.Fernet`, key sourced from an environment variable) — not a full KMS/secrets-manager integration. This is a deliberate, practical choice for the current deployment stage, not an oversight; it can be upgraded to a real KMS later without changing the surrounding broker logic, since the key is only used in one place (encrypt/decrypt helper functions).

---

## 0. MANDATORY FIRST STEP — Verify n8n Credential API Feasibility

**Do this before writing any broker code in §3.** The entire credential broker design in this spec assumes n8n's REST API supports programmatically creating and updating credential objects (`POST /api/v1/credentials`, and an update equivalent). This has varied across n8n versions/editions and is not yet confirmed against the actual n8n instance this project runs on.

Before building anything else in this spec:
1. Confirm which n8n version/edition is actually running (self-hosted community, self-hosted with license, or n8n Cloud) and whether its REST API is enabled.
2. Using n8n's own API docs for that exact version, attempt a manual test (e.g. via `curl` or Postman, not yet wired into the app) to create a credential object of a relevant type (e.g. a Gmail OAuth2 credential) via the API, and then update it.
3. Confirm whether the dynamic-credential-resolution approach described in §3.4 Pattern A (a workflow node resolving its credential from a field in the incoming payload) is actually supported by this n8n version, or whether Pattern B (per-org workflow duplication) is required instead.
4. Record the outcome at the top of §3.4 in this document (which pattern was chosen and why) before proceeding to implement the broker.

**If step 2 or 3 fails** — i.e., the n8n instance does not support programmatic credential provisioning the way this spec assumes — stop and flag this back for a redesign conversation before writing any more of the broker. Do not silently fall back to injecting raw tokens directly into action payloads (the rejected approach (a)) as a workaround; that was explicitly ruled out for security reasons and needs a real design discussion, not a quiet substitution.

---

## 1. Context: Why This Spec Exists

An independent codebase audit (already performed, do not repeat it) confirmed the following about the CURRENT state of the repo, which this spec supersedes/replaces where it conflicts:
- The system is currently **single-tenant**: one row in `user_registry.csv`, one row in `user_profiles`, hardcoded receiver email in backend code.
- n8n currently contains **business logic**, not just integration plumbing — e.g. `Master Meeting Controller.json` computes free/busy slots and makes branching decisions itself. This is the source of the "split-brain" fragility (mismatched payload schemas forcing the planner agent to inject fake placeholder IDs like `mock_mail_id_123`).
- n8n's credential store today is a single global set of OAuth connections. There is no per-tenant credential concept.
- There is no authentication on any API endpoint.

This spec fixes the **architectural foundation** underlying all of that. It does not yet fix every endpoint's auth middleware or rewrite every n8n workflow — those are follow-up specs — but every follow-up spec will assume the data model and contract defined here already exist.

---

## 2. Tenancy & Identity Data Model

### 2.1 Core Entities

**Organization (tenant)**
- Represents one customer/company using Maileo.
- Fields: `id (UUID, PK)`, `name`, `slug (unique, URL-safe)`, `created_at`, `plan_tier` (free text for now, e.g. `"trial"`, `"standard"` — no billing logic required yet), `status` (`active` / `suspended`).

**User**
- A human who logs into Maileo, belongs to exactly one organization (single-org membership is sufficient for v1; do not design for a user belonging to multiple orgs yet — that's unnecessary complexity for this stage).
- **Login is Google OAuth sign-in only.** Do not build password-based auth, password hashing, password reset flows, or email verification flows — none of that is needed.
- Fields: `id (UUID, PK)`, `organization_id (FK → organizations.id)`, `email (unique within org, taken from the Google account)`, `full_name` (from Google profile), `google_subject_id (unique, the stable Google account identifier — `sub` claim from the OAuth/OIDC token — this is what you match on at login, not email alone, since email can theoretically change)`, `role` (enum: `owner`, `admin`, `member` — `owner`/`admin` can manage integrations and credentials, `member` can only use the dashboard/approve drafts), `created_at`, `last_login_at`.
- First-login behavior: if a Google account signs in and no `users` row exists for that `google_subject_id`, this is a new-user flow — see note in §6 checklist about whether this creates a brand-new organization (self-serve signup) or requires an invite to an existing one; for this spec, assume **invite-only** (an `owner`/`admin` must pre-create the user row or an invitation record) rather than open self-serve org creation, since self-serve signup/billing is not in scope yet.

**Session / Auth tokens**
- After Google OAuth sign-in succeeds and the app resolves/creates the corresponding `users` row, issue Maileo's own JWT access tokens (short-lived, ~15 min) + refresh tokens (longer-lived, stored hashed in DB so they can be revoked) — the app's own API should never depend on re-validating a Google token on every request. Every JWT payload must include `user_id`, `organization_id`, and `role` so every downstream request can be scoped without an extra DB lookup on the hot path.
- Note: this "sign in with Google" flow for *dashboard login* is a separate concern from the *platform_connections* OAuth grants in §3 (where an org connects its Gmail/Slack/Jira/etc. for Maileo to act on its behalf). They may both involve Google OAuth for the Gmail case, but serve different purposes (identity vs. delegated action) and must not be conflated into one token/flow.

### 2.2 Retrofitting Existing Tables

Every existing operational table must be amended to carry `organization_id` (and where relevant `user_id`) as a **non-nullable foreign key** going forward:

| Table | Change Required |
| :--- | :--- |
| `email_actions` | Add `organization_id UUID NOT NULL REFERENCES organizations(id)`. Add index on `(organization_id, created_at)`. |
| `draft_replies` | Add `organization_id UUID NOT NULL REFERENCES organizations(id)` (denormalized from the parent `email_actions` row for query simplicity, kept in sync at write time). |
| `user_profiles` | This table currently means "the single user's profile." Repurpose it to mean **"one row per `users.id`"** — add `user_id UUID NOT NULL UNIQUE REFERENCES users(id)`, drop the `WHERE id = (SELECT id FROM user_profiles LIMIT 1)` pattern entirely; profile fetches must always be `WHERE user_id = :current_user_id`. |
| `knowledge_base` | Add `organization_id UUID NOT NULL REFERENCES organizations(id)`. RAG retrieval queries must always filter by `organization_id` — this is a hard security requirement, not an optimization: one org must never retrieve another org's policy knowledge. |
| `tasks` | Either formally deprecate and drop this table (it is currently dead/unused per the audit) or, if kept, add `organization_id` the same way. Default recommendation: drop it; nothing reads or writes it today. |

### 2.3 Migration Plan for Existing Data

1. Create a single "default" organization row (e.g. `slug = "default"`) to own all pre-existing data.
2. Create a `users` row for the existing hardcoded user (from `user_registry.csv`), linked to the default org.
3. Backfill `organization_id` on all existing rows in `email_actions`, `draft_replies`, `user_profiles`, `knowledge_base` to point at the default org.
4. Only after backfill succeeds, alter the columns to `NOT NULL`.
5. Write this as an explicit, idempotent migration script (not a manual one-off), since this same pattern will be needed again in staging/production environments.

### 2.4 Authorization Rules (apply everywhere, no exceptions)

- Every API endpoint that touches `email_actions`, `draft_replies`, `knowledge_base`, or `user_profiles` MUST derive `organization_id` from the authenticated JWT — never from a request body/query parameter the client controls. A client sending `organization_id` in a payload must have that value ignored/rejected, not trusted.
- Every SQL query against these tables MUST include `WHERE organization_id = :org_id` as a non-optional clause. Recommend a thin repository/query-helper layer that makes it structurally hard to forget this (e.g., a base query function that always takes `org_id` as a required argument), rather than relying on every endpoint author remembering it.

---

## 3. Per-Tenant Credential Broker

### 3.1 Purpose

Each organization connects its own accounts for some subset of: Gmail, Google Calendar, Slack, Jira, Notion, Outlook/Microsoft Graph, Microsoft Teams. The broker is the single service responsible for:
1. Storing each org's OAuth tokens securely.
2. Refreshing expired access tokens.
3. Provisioning/updating the corresponding credential object inside n8n **at the moment an action needs to run**, via n8n's credential REST API (chosen approach — the broker never injects raw tokens directly into action-request payloads sent to n8n; n8n always pulls the credential by reference, internally, the way it normally does for any of its nodes).
4. Logging every provisioning event for audit purposes.

### 3.2 Data Model

**`platform_connections`** table:
- `id (UUID, PK)`
- `organization_id (FK → organizations.id)`
- `platform (enum: gmail, google_calendar, slack, jira, notion, outlook, ms_teams)`
- `n8n_credential_id (string, nullable)` — the ID of the credential object currently provisioned in n8n for this org+platform pair, if one currently exists.
- `encrypted_access_token (bytea)` — encrypted at rest (application-level encryption using a key from a secrets manager/KMS, not just relying on DB-level encryption).
- `encrypted_refresh_token (bytea)`
- `token_expires_at (timestamp)`
- `scopes_granted (text[])`
- `connected_by_user_id (FK → users.id)` — who performed the OAuth connect, for audit.
- `status (enum: active, expired, revoked, error)`
- `last_refreshed_at`, `created_at`, `updated_at`

**`credential_provisioning_log`** table (audit trail):
- `id`, `platform_connection_id (FK)`, `action` (`provisioned`, `refreshed`, `revoked`, `provision_failed`), `n8n_credential_id`, `triggered_by_request_id` (correlates to the action request that needed this credential), `created_at`, `error_detail (nullable)`.

### 3.3 Provisioning Flow (the actual broker logic)

When Python needs to execute an action for organization `X` on platform `P` (e.g., send a Gmail reply for org X):

1. Look up `platform_connections` for `(organization_id=X, platform=P)`.
   - If no row exists or `status != active` → fail fast with a clear `CREDENTIAL_NOT_CONNECTED` error; do not attempt to call n8n. Surface this back up so the user is told "connect your Gmail account" rather than a generic failure.
2. Check `token_expires_at`. If expired or expiring within a safety buffer (e.g. 2 minutes):
   - Call the platform's OAuth token-refresh endpoint using the stored encrypted refresh token.
   - Update `encrypted_access_token`, `token_expires_at`, `last_refreshed_at` in the same transaction.
   - If refresh fails (refresh token revoked/invalid) → set `status = error`, log it, and fail fast with `CREDENTIAL_REFRESH_FAILED` so the org is prompted to reconnect.
3. Call n8n's credential API to provision/update the credential object for this org+platform:
   - If `n8n_credential_id` is null (first time), call n8n's "create credential" API endpoint with the current access token/refresh token and store the returned credential ID in `platform_connections.n8n_credential_id`.
   - If `n8n_credential_id` already exists, call n8n's "update credential" API endpoint to push the refreshed token into that existing credential object, rather than creating a new one each time (avoids credential sprawl inside n8n).
4. Write a row to `credential_provisioning_log`.
5. Only now does Python send the actual action request to the relevant n8n webhook, including the `n8n_credential_id` (or the workflow is already statically wired to reference that credential ID per org — see 3.4 for the two viable patterns) so the n8n node executes using the correct org's credentials.

### 3.4 How n8n Workflows Reference the Per-Tenant Credential

Two patterns are viable; pick ONE as the standard (recommend the first for simplicity at this stage):

**Pattern A — One shared workflow per action type, credential passed dynamically.**
n8n supports referencing credentials dynamically via expressions in newer versions; the workflow's node is configured to resolve its credential from a field in the incoming webhook payload (the `n8n_credential_id` the broker just provisioned) rather than a statically assigned credential in the editor. One workflow per action type (e.g., one "send email" workflow) serves all orgs.

**Pattern B — Per-org workflow instances.**
A dedicated copy of each workflow is provisioned per organization (via n8n's API, which can duplicate workflows programmatically), with that org's credential statically assigned inside its copy. More n8n-side object sprawl, but avoids any dynamic-credential-resolution limitations if Pattern A proves unreliable on the n8n version in use.

Document which pattern was actually implemented once a decision is made during Antigravity's implementation — if Pattern A is not reliably supported by the n8n version/plan available, fall back to Pattern B and note that explicitly in this spec's changelog.

### 3.5 Security Requirements for the Broker

- Access/refresh tokens are encrypted at rest using **Python's `cryptography.Fernet`** with a single symmetric key sourced from an environment variable (e.g. `TOKEN_ENCRYPTION_KEY`), not relying on Postgres-level encryption alone. Implement this as one small shared helper module (`encrypt_token(plaintext) -> bytes` / `decrypt_token(bytes) -> plaintext`) that every place touching `encrypted_access_token`/`encrypted_refresh_token` goes through — never inline the Fernet calls at each call site. Generate the key once (`Fernet.generate_key()`), store it only in the environment/deployment secrets, and document clearly that losing this key means every stored token becomes permanently unrecoverable (all orgs would need to reconnect their platforms) — this is an accepted trade-off for now, not something to silently work around. Never log raw token values anywhere, including in `requests.log` or the provisioning log's `error_detail`.
- The broker's own credentials to call n8n's API (the n8n API key) must itself be stored in a secrets manager / environment variable, never hardcoded, and scoped to only the credential-management endpoints it needs.
- Every provisioning/refresh/revoke event is logged (append-only) with enough detail to answer "which org's credentials were touched, when, and why" during a security review — without ever logging the token value itself.
- When a user disconnects a platform (revoke), the broker must: revoke the token with the platform's own revocation endpoint where supported, delete/invalidate the corresponding n8n credential, and mark the `platform_connections` row `status = revoked`. A revoked connection must not be silently reused.

---

## 4. The Python ↔ n8n Action Contract

This is the piece that ends the split-brain problem. From this point forward, **n8n contains no business logic for any action workflow** — no branching based on business rules, no "compute available meeting slots" logic, no urgency-based routing decisions. n8n's job is: receive a fully-resolved instruction, execute it using the correct per-tenant credential, and report back what happened. All decisions happen in Python/LangGraph.

### 4.1 Two Request Types

**QUERY requests** — read-only, no external side effects (e.g., "what are this org's free/busy slots on their calendar for the next 3 days"). Results feed back into LangGraph state so Python can make a decision. n8n performs the read call to the external platform and returns the raw data; it does not interpret, filter, or make decisions about it.

**EXECUTE requests** — write operations with real side effects (send an email, create a calendar event, post a Jira ticket, post a Slack message). These require an idempotency key (see 4.3) and are logged to an action audit trail.

### 4.2 Standard Request Schema (Python → n8n)

Every request sent to any n8n webhook, regardless of action type, follows this envelope:

```json
{
  "contract_version": "1.0",
  "request_id": "uuid — unique per request, used for tracing and idempotency",
  "organization_id": "uuid",
  "request_type": "QUERY | EXECUTE",
  "action": "send_email | create_calendar_event | post_jira_ticket | post_slack_message | query_calendar_freebusy | ...",
  "platform": "gmail | google_calendar | slack | jira | notion | outlook | ms_teams",
  "n8n_credential_id": "the credential ID the broker just provisioned/confirmed",
  "idempotency_key": "required for EXECUTE requests — see 4.3",
  "parameters": {
    "... fully resolved, final parameters specific to this action — e.g. for send_email: recipient, subject, body, thread_id. n8n must never need to compute, infer, or default any of these fields itself."
  },
  "metadata": {
    "confidence_score": "optional, for audit/logging only — n8n must not branch on this value",
    "source_email_action_id": "optional correlation ID back to the triggering email_actions row",
    "issued_by": "agent name/version that generated this request, for traceability"
  }
}
```

**Hard rule for Antigravity when implementing/rewriting n8n workflows:** if a workflow node needs an `IF` branch that depends on anything other than "did the platform API call succeed or fail," that branch represents business logic that must move to Python instead. The only branching n8n workflows should contain is technical error handling (retry on 429, map platform error codes), never business decisions.

### 4.3 Idempotency (EXECUTE requests only)

- Every EXECUTE request carries a client-generated `idempotency_key` (e.g., a deterministic hash of `request_id`, or a key the Python side generates and persists before sending).
- n8n workflows for EXECUTE actions must, as their first step, check an idempotency store (can be a simple Postgres/Redis-backed table: `idempotency_key`, `request_id`, `status`, `result`, `created_at`) to see if this exact action was already successfully executed. If so, return the prior result instead of re-executing (prevents duplicate sends if Python retries after a timeout without knowing if the first attempt succeeded).
- This directly closes the gap the audit flagged: *"if n8n fails to send an email, FastAPI still marks the draft as Executed."* Idempotency plus a proper synchronous/callback response (4.4) replaces that silent-failure risk.

### 4.4 Standard Response Schema (n8n → Python)

Prefer a synchronous HTTP response from the webhook call itself where the platform API involved responds quickly (most QUERY calls, simple EXECUTE calls like posting a Slack message). For slower operations, use a callback pattern (n8n calls back to a Python webhook endpoint when done) rather than leaving Python to assume success.

```json
{
  "contract_version": "1.0",
  "request_id": "echoes the original request_id",
  "status": "success | failure | partial",
  "external_ids": {
    "...platform-specific IDs created by this action, e.g. google_event_id, jira_issue_key, slack_message_ts — never fabricated placeholder values"
  },
  "error": {
    "code": "RATE_LIMITED | AUTH_EXPIRED | INVALID_PAYLOAD | PLATFORM_UNAVAILABLE | UNKNOWN",
    "message": "human-readable detail",
    "platform_raw_error": "optional, the raw error from the underlying platform API for debugging"
  },
  "executed_at": "timestamp"
}
```

**Hard rule:** n8n must never fabricate a placeholder ID (no more `mock_mail_id_123`-style values) to satisfy a downstream expression. If a required field is missing from the Python-sent request, that is a contract violation — n8n returns `INVALID_PAYLOAD` and Python's planner agent must be fixed to always send complete parameters, not patched over inside n8n.

### 4.5 Standardized Error Codes (for Python's retry/self-healing logic)

Python's error-handling/self-healing logic (existing fallback behavior in `classifier_agent.py`/`planner_agent.py`, to be extended) should branch on these standardized codes rather than parsing n8n's raw error text:

| Code | Meaning | Expected Python Behavior |
| :--- | :--- | :--- |
| `RATE_LIMITED` | Platform returned HTTP 429 | Exponential backoff retry (queue the request, retry later) |
| `AUTH_EXPIRED` | Credential invalid/expired at execution time despite broker's check | Trigger broker re-provisioning (3.3) once, then retry; if it fails twice, surface `CREDENTIAL_REFRESH_FAILED` to the user |
| `INVALID_PAYLOAD` | Contract violation — missing/malformed parameters | Do NOT retry blindly; log as a bug, route to a human/staging review |
| `PLATFORM_UNAVAILABLE` | Upstream platform outage | Retry with backoff, cap retry count, then route to staging |
| `UNKNOWN` | Anything uncategorized | Treat conservatively — route to staging/human review rather than silently retrying |

---

## 5. Summary of New/Changed Database Objects

```sql
CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    plan_tier TEXT NOT NULL DEFAULT 'trial',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    email TEXT NOT NULL,
    full_name TEXT,
    password_hash TEXT,
    sso_subject_id TEXT,
    role TEXT NOT NULL DEFAULT 'member',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMP,
    UNIQUE (organization_id, email)
);

CREATE TABLE platform_connections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    platform TEXT NOT NULL,
    n8n_credential_id TEXT,
    encrypted_access_token BYTEA,
    encrypted_refresh_token BYTEA,
    token_expires_at TIMESTAMP,
    scopes_granted TEXT[],
    connected_by_user_id UUID REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'active',
    last_refreshed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (organization_id, platform)
);

CREATE TABLE credential_provisioning_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform_connection_id UUID NOT NULL REFERENCES platform_connections(id),
    action TEXT NOT NULL,
    n8n_credential_id TEXT,
    triggered_by_request_id UUID,
    error_detail TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE idempotency_records (
    idempotency_key TEXT PRIMARY KEY,
    request_id UUID NOT NULL,
    status TEXT NOT NULL,
    result JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Amendments to existing tables (apply via migration, see §2.3):
ALTER TABLE email_actions ADD COLUMN organization_id UUID REFERENCES organizations(id);
ALTER TABLE draft_replies ADD COLUMN organization_id UUID REFERENCES organizations(id);
ALTER TABLE user_profiles ADD COLUMN user_id UUID REFERENCES users(id);
ALTER TABLE knowledge_base ADD COLUMN organization_id UUID REFERENCES organizations(id);
-- After backfill (§2.3 step 4), alter all of the above to SET NOT NULL.
```

---

## 6. Implementation Checklist for Antigravity

0. **Complete §0 (n8n credential API feasibility check) first.** Do not proceed to step 3 below until this is done and the chosen pattern (§3.4 A or B) is recorded.
1. Create the migration adding `organizations`, `users`, `platform_connections`, `credential_provisioning_log`, `idempotency_records`, plus the amendments to existing tables, and the backfill script described in §2.3.
2. Implement Google OAuth sign-in for the dashboard (not password-based auth) plus Maileo's own JWT issuance on top of it, an auth-required dependency injected into every existing FastAPI route, and remove every `LIMIT 1` / hardcoded-user query pattern, replacing with `WHERE organization_id = :org_id` (and `user_id` where applicable) derived from the authenticated token. Confirm the invite-only first-login behavior described in §2.1 rather than allowing arbitrary Google accounts to self-provision new organizations.
3. Implement the credential broker as its own module (`backend/app/credential_broker.py` or similar): token storage/encryption, refresh logic, and the calls to n8n's credential API (create/update), exactly as described in §3.3.
4. Define the request/response envelope schemas from §4.2/§4.4 as Pydantic models shared across the codebase, and update `dispatcher.py` to always construct requests in this shape.
5. Audit every existing n8n workflow (`Draft Execution.json`, `Master Meeting Controller.json`, `Post Urgent_Fire_v2.json`, `Vision Main Automation...json`, `Migration Workflow.json`) and flag every branch/decision node that contains business logic — list them out explicitly as a precursor to the follow-up spec that will redesign each workflow to be a thin executor per §4.2's hard rule.
6. Implement the idempotency check/store and wire it into at least one EXECUTE action end-to-end as a proof of concept before rolling it out to all actions.
7. Do not yet build the OAuth "connect your platform" frontend screens or redesign all 5 non-Gmail n8n workflows — flag these as ready for the next spec once steps 1–6 are done and verified.

---

*End of Spec 01. Once Antigravity has implemented and verified this foundation, request Spec 02 (per-platform OAuth connect flows + the first redesigned n8n workflow as a thin executor, likely Gmail send + Calendar as the pilot) before proceeding further.*
