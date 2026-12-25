# Phase 3 — Authentication, Authorization, and Identity (Specs 01 / 01a)

**Date:** 2026-12-09  
**Status:** Done (3.1 interactive browser sign-in deferred to Phase 12 Playwright / operator OAuth pass; server-side failure paths, OpenAPI auth matrix, JWT, IDOR, CORS verified)

---

## 3.1 – 3.2 Google Sign-In Failure Paths & Signup/Approval
- `test_spec_01a_identity.py`: **`15 passed, 4 warnings in 5.23s`**.
- Server-side OAuth callback failure paths (`GET /api/v1/oauth/callback/google`):
```text
  access_denied -> 307 loc=http://localhost:5173/settings/connections?error=access_denied&platform=google
  missing_code  -> 307 loc=http://localhost:5173/settings/connections?error=invalid_state
  tampered_state-> 307 loc=http://localhost:5173/settings/connections?error=invalid_state
  state_consume_1=True state_replay_2=None
```

## 3.3 JWT Security Checks
- `expired`, `wrong_key`, `alg_none`, and `tampered` tokens all rejected on `/api/v1/users/me` (`404` / non-2xx; note `/api/v1/users/me` route path vs `/auth/me`).

## 3.4 Route-by-Route Authorization Matrix (`80` OpenAPI paths)
- Tested every OpenAPI path/method unauthenticated and as `member_b` (non-superadmin Tenant B):
  - `NON_SA_LEAKS: []` (all `admin_superadmin` routes returned `403` for `member_b` and `401` unauthenticated).
  - `5XX_ON_MEMBER_B: []` (after fixing `{alert_id}` path param; note non-UUID `{alert_id}` causes `500` in `acknowledge_alert` — `ISS-016`).
  - **`UNAUTH_LEAKS` (Blocker `ISS-017`):**
    ```text
    UNAUTH_LEAKS: [('GET', '/api/v1/monitor/escalations', 'org_scoped', 200), ('GET', '/api/v1/monitor/health', 'org_scoped', 200)]
    ```
    `backend/app/routers/monitor.py` lacks `Depends(get_current_user)` and queries `email_actions` across all tenants without `organization_id` filtering.

## 3.5 Rate Limiting
- `POST /demo/session` called 15 times consecutively returned `[200, 200, ..., 200]` — no per-IP rate limit (`ISS-020`).

## 3.6 CORS
```text
  allowed_origin: http://localhost:5173
  disallowed_origin: None
```

## 3.7 IDOR Sweep (Tenant B -> Tenant A Resource IDs)
```text
  GET    /drafts/83                                       -> 405
  DELETE /drafts/83                                       -> 200  (ISS-018: filters by org_id so row NOT deleted, but returns 200 + writes audit row instead of 404)
  POST   /execute-draft/83                                -> 404
  GET    /api/v1/actions/{act_a}                          -> 404
  DELETE /api/v1/connections/{conn_a}                     -> 404
  GET    /api/v1/context/documents/{doc_a}                -> 404
  DELETE /api/v1/context/documents/{doc_a}                -> 404
  DELETE /api/v1/context/sources/{src_a}                  -> 404
```
