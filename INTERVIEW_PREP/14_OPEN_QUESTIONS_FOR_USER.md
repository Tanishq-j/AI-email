# 14 — Open Questions for User (`[UNKNOWN]` / `NEEDS USER INPUT`)

> **30-Second Summary:** Items that cannot be verified from the repository alone. Review these before tomorrow's interview so you can answer cleanly from your own memory.

---

1. **Origin of Hackathon / Prototype Metrics (`05_RESUME_CLAIMS_VERIFICATION.md`):**
   - Where were `91.2%` on `250 scenarios`, `13.6%` → `86.4%` to `95.6%`, `96.5%` PDF field match, `94%` injection block rate, and `3.1–7.5 s` measured? (External hackathon notebook/slides from AlgosQuest '25?)
   - *Why an interviewer might ask:* AZ4C interviewers often dig into how a validation set was labeled and whether there was train/prompt leakage.
2. **AlgosQuest '25 Hackathon Details:**
   - What was your exact team size, your personal role, and what did the judges specifically praise?
   - *Why an interviewer might ask:* Behavioral questions about ownership and teamwork.
3. **Choice of `0.85` / `0.60` Confidence Thresholds (on Resume):**
   - How did you originally pick `0.85` and `0.60` in the hackathon pitch, and are you comfortable explaining why you replaced auto-execution with explicit human approval (`POST /execute-draft/{id}`) during production hardening?
4. **Live Notification Channels (`Telegram` / `Twilio`):**
   - Will you keep Telegram/Twilio as "implemented & unit-tested, awaiting live keys" or configure them before any live demo?
5. **Which Parts You Wrote vs. AI-Assisted (`docs/AGENT_RULES.md`):**
   - Be ready to state clearly: you owned the architecture specs, security gates (`STOP A–G`), trade-offs (`DirectExecutor` vs n8n, Neon + FastEmbed for `e2-micro`), and verification, while using AI coding tools for implementation speed.
