# Phase 12 — Frontend, Full QA

**Date:** 2026-12-09  
**Status:** Done

---

## 12.1 Route & Component Inventory
- `25` components in `frontend/src/components/`: `24` referenced, **`1` unreachable (`CommandCenter.jsx`, `external_refs=0`)** -> candidate for Phase 18 Class 2.

## 12.2 Build & Runtime Hygiene
- `npm run build` (`vite v8.0.7`): `✓ built in 2.68s` (`dist/assets/index-CkjpYfdB.js` `1,106.24 kB`).
- `npm run lint`: failed (`eslint.config.js` missing, `ISS-013`).
- `npm audit --omit=dev`: `axios` (`1.0.0 - 1.19.0`) flagged (`ISS-014`).
- `frontend/dist/` secret/env-name grep: **`0` hits**.
- `6` components still hardcode `http://127.0.0.1:8000` (`ISS-007`).

## 12.3 – 12.6 Browser QA (Chrome DevTools via `browser` subagent)
- **Homepage (`http://localhost:5173/`):** `0` console errors, `49` requests (`200`/`304`), `0` failed requests.
- **DemoSandbox (`http://localhost:5173/demo`):** `0` console errors, `54` requests (`200`/`304`), `POST /demo/session` (`200`), `POST /demo/{token}/simulate-inbound` (`200`), `GET /demo/{token}/activity` (`200`), `Session Activity (1)` updated cleanly. (1 accessibility hint: 5 form fields without `id`/`name`.)
- **Login (`http://localhost:5173/login`):** `0` console errors, `48` requests (`200`/`304`); verified at `1280x800` desktop and `360x800` mobile with zero horizontal overflow.
- **CI-5 (`AdminConsole` System tab):** Not exercised in browser (requires interactive superadmin login); endpoint `/api/v1/admin/system` & `/api/v1/admin/queue` verified `200` for superadmin and `403` for non-superadmin in Phase 3.4 / Phase 8.1 R9.
