# Provider Data Terms, Retention, and Compliance Notes (Spec 03b §6)

**Date Checked:** 2026-11-19  
**Scope:** Groq Cloud API & Google Gemini API Data Policies

---

## 1. Groq Cloud API Terms

- **Source URL:** https://wow.groq.com/terms-of-use/ & https://groq.com/privacy-policy/ (Checked: 2026-11-19)
- **Training on Customer Data:** **NO.** Groq does not use customer input prompts, completions, or API data to train or fine-tune models.
- **Data Retention:** Transient processing by default. Log data (metadata and ephemeral request payloads) is retained for abuse monitoring for up to 30 days, after which it is purged.
- **Enterprise Status:** Commercial use is permitted under the standard Groq Cloud Terms.
- **Compliance Wording for Privacy Page:** "Groq Cloud processes message snippets ephemerally to classify intent and draft responses; customer prompts are not used to train models and are retained for abuse detection for up to 30 days."

---

## 2. Google Gemini API Terms (Paid vs. Unpaid Distinction)

- **Source URL:** https://ai.google.dev/gemini-api/terms (Checked: 2026-11-19)
- **Unpaid Tier (Free API Key without Cloud Billing):**
  - **Training on Data:** **YES.** Google's terms explicitly state that for unpaid services, submitted content and responses may be reviewed by human reviewers and used to improve Google products, services, and machine-learning technologies.
  - **Confidential / Sensitive Data:** Users are instructed *not* to submit personal or confidential data on unpaid services.
  - **Territorial Restriction:** API clients provided to users in the European Economic Area (EEA), the United Kingdom, or Switzerland **must not** use unpaid services for personal data.
- **Paid Tier (API Key associated with a Google Cloud Billing Account):**
  - **Training on Data:** **NO.** API usage under a billing-enabled Google Cloud project is classified as a *Paid Service* (even if total volume stays within free tier thresholds). Google does not use prompts or completions to train Google models.
  - **Confidential / Personal Data:** Protected under enterprise cloud data terms.

---

## 3. Gemini Content Gate & Operator Procedure (§6.2)

To prevent accidental transmission of personal email data under Google's unpaid training terms, Maileo enforces the **Gemini Content Gate**:

### Gate Rule
By default, `GEMINI_PAID_TERMS_CONFIRMED=false`.  
While `false`, the `GeminiProvider` is **hard-disabled** in the chain. All AI calls flow through `groq` with fallback to `rules`.

### Operator Activation Checklist
To enable Google Gemini in Maileo:
1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Select your project and verify that an **active Billing Account** is linked under **Billing**.
3. In **APIs & Services > Google AI Studio / Gemini API**, generate an API key from this billing-enabled project.
4. **Mandatory Cost Controls:**
   - Under **Billing > Budgets & Alerts**, create a monthly budget alert (e.g., $10 or $25) to prevent billing runaway.
   - Under **APIs & Services > Quotas**, cap maximum queries per minute and per day.
5. In your `.env` file, set:
   ```bash
   GEMINI_API_KEY=your_billing_linked_key
   GEMINI_PAID_TERMS_CONFIRMED=true
   LLM_ALLOW_EEA_FREE_TIER=false
   ```
6. Restart the worker. The Admin Console will now show `GeminiProvider` as **Active (Paid Terms Confirmed)**.
