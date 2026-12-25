# Content Columns Inventory & Encryption Specification (Spec 05 §4.1, Spec 05V A8)

**Last Audit Date:** 2026-11-20  
**Status:** MultiFernet Versioned Envelope Encryption (`enc:v1:<key_id>:<token>`)

---

## 1. Complete Column Inventory Across All Tables

| Table Name | Column Name | Type | Encrypted | Reason / Handling Decision |
| :--- | :--- | :--- | :---: | :--- |
| `email_actions` | `payload` | `JSONB` | **YES** | Contains raw email body, text snippet, and message details. Free-text fields within `payload` (`body`, `content`, `snippet`, `suggested_draft`, `intelligence_reasoning`) are encrypted using `enc:v1:<key_id>:<token>`. |
| `draft_replies` | `content` | `TEXT` | **YES** | Suggested AI email reply body. Encrypted at rest. |
| `draft_replies` | `reasoning` | `TEXT` | **YES** | AI internal reasoning and rationale. Encrypted at rest. |
| `knowledge_base` | `content` | `TEXT` | **YES** | User/tenant proprietary knowledge notes. Encrypted at rest. |
| `context_documents` | `content_enc` | `TEXT` | **YES** | Full extracted document text. Encrypted at rest via MultiFernet. |
| `context_documents` | `title_enc` | `TEXT` | **YES** | Document title / subject. Encrypted at rest via MultiFernet. |
| `context_chunks` | `content_enc` | `TEXT` | **YES** | Dense text chunk. Encrypted at rest via MultiFernet. |
| `context_inbox` | `payload_enc` | `TEXT` | **YES** | Raw inbound webhook JSON payload. Encrypted at rest. |
| `contact_methods` | `value_enc` | `TEXT` | **YES** | Phone number, Telegram chat ID, or WebPush subscription JSON. Encrypted at rest. |
| `contact_methods` | `value_hash` | `TEXT` | **HASHED (HMAC)** | Keyed HMAC-SHA256 hash for uniqueness check without storing plaintext. |
| `alerts` | `source_type` / `source_id` | `TEXT` | **PLAINTEXT** | Minimal identifiers only (e.g. `email_action`, UUID). Contains ZERO email content, subject, or message body. |
| `alert_deliveries`| `error_code` / `provider_ref` | `TEXT` | **PLAINTEXT** | Sanitized provider status codes and IDs only. Contains ZERO message content. |
| `context_chunks` | `embedding` | `ARRAY`/`vector` | **NO (PLAINTEXT NUMERIC)** | **Embeddings are NOT encrypted.** Numerical float values representing the dense semantic vector (e.g. 384 dimensions) must remain in plaintext float/vector format so that PostgreSQL and vector distance operators (`<=>`, `<->`) can compute distance in SQL. |
| `email_actions` | `subject` | `TEXT` | **PLAINTEXT** | Kept in plaintext to allow UI sorting, fast inbox listing, and search without decrypting thousands of rows in memory. |
| `email_actions` | `sender` / `receiver` | `TEXT` | **PLAINTEXT** | Structured communication metadata required for filtering, allowlists, and triage routing. |
| `draft_replies` | `subject` / `recipient` | `TEXT` | **PLAINTEXT** | Header metadata required for draft list indexing and filtering. |
| `tasks` | `summary` | `TEXT` | **PLAINTEXT** | Legacy quarantined demo table; not used for customer communications. |

---

## 2. Encryption Format & MultiFernet Key Rotation

All encrypted content is formatted as:
```
enc:v1:<key_id>:<fernet_token>
```
- `<key_id>`: First 8 hex characters of `SHA-256(fernet_key_bytes)`.
- `<fernet_token>`: Authenticated AES-128-CBC + HMAC-SHA256 Fernet ciphertext.
- **Key Rotation**: Supported via comma-separated `TOKEN_ENCRYPTION_KEYS` where the first key is the active primary key for new encryptions, and fallback keys decrypt existing ciphertexts.
- **CLI Commands**:
  - `python -m app.cli crypto encrypt-existing`: Encrypts legacy plain-text rows.
  - `python -m app.cli crypto rotate`: Re-encrypts ciphertexts encrypted under old key IDs to the active key ID.

---

## 3. Marker Sweep Protocol & Results (STOP 3)

The marker sweep verifies that no raw message content leaks into database text columns in plaintext.

### Protocol:
1. Seed test records with distinct UUID markers:
   - `MARKER_EMAIL_BODY_abc123` in email body.
   - `MARKER_DRAFT_BODY_def456` in draft reply content.
   - `MARKER_DOC_CONTENT_ghi789` in context document content.
   - `MARKER_CHUNK_CONTENT_jkl012` in context chunk text.
2. Query every text, varchar, and jsonb column across all public tables using `LIKE '%MARKER_%'`.
3. Verify that zero plaintext matches are found in message content fields.
