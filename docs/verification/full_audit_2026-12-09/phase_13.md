# Phase 13 — API Contract and CLI

**Date:** 2026-12-09  
**Status:** Done

---

## 13.1 OpenAPI Completeness
```text
13.1 OPENAPI_PATHS=80 missing_desc=0 missing_200_202=0
```

## 13.4 CLI Enumeration & Safe Execution
- `python -m app.cli --help` lists `4` subcommands: `n8n`, `prompts`, `context`, `crypto`.
- Verified:
  - `python -m app.cli n8n cleanup-all --dry-run` -> `Found 0 maileo workflows in n8n. Found 0 maileo credentials in n8n.`
  - `python -m app.cli context reembed` -> `64/64 chunks updated` (Phase 10)
  - `python -m app.cli context eval` -> `Recall@5: 93.3% (14/15), Privacy Leakage Violations: 0` (Phase 10)
  - `python -m app.cli prompts --help` & `python -m app.cli crypto --help` -> exit `0`.
