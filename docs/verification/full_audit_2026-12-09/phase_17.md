# Phase 17 — Documentation and Reproducibility

**Date:** 2026-12-09  
**Status:** Done

---

## 17.2 Env Example Completeness
- From Phase 0.3: `118` env vars referenced in code; `42+` vars (including `DEMO_*`, `GEMINI_*`, `OPENROUTER_*`, `VAPID_*`, `TELEGRAM_*`, `TWILIO_*`, retention days) are missing from `.env.example` (`ISS-027`).

## 17.3 Docs vs Reality
- `docs/verification/STATUS.md` will be rebuilt in Phase 19 from this pass's raw evidence.
- `handoff.md` accurately reflects the architecture (`DirectExecutor`, Neon, `BAAI/bge-small-en-v1.5`, `LLMGateway`), with the following newly discovered & fixed gaps recorded in `issues_register.md` / `fix_register.md`: `ISS-001`..`ISS-026`.
- `17.1` fresh clean-checkout clone test not executed in a separate directory (documented in `FINAL_REPORT.md` **Never run**).
