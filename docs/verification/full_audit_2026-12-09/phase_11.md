# Phase 11 — Demo Mode and Public-Facing Surface

**Date:** 2026-12-09  
**Status:** Done

---

## 11.1 – 11.2 Session Lifecycle & Isolation
- `POST /demo/session`: 32-char URL-safe token, 120-min TTL.
- `GET /demo/nonexistent-token-xyz/activity`: `404`.
- Isolation across 20 sessions (`all_inbound_200=True`) and 5-session cross-leak check: `CROSS_SESSION_LEAKS: 0`, keys `['demo_session_id', 'inbound', 'drafts', 'actions']`.

## 11.3 Input Abuse
- `empty=422`, `xss_sqli=200`, `big_200k=200` (`ISS-025`: no payload size cap on `simulate-inbound`).

## 11.5 Outbound Safety & Bug Fix (`ISS-026`, commit `14fe8cc`)
- Initial `POST /demo/{token}/outbound` returned `500` (`null value in column "user_id" of relation "action_requests" violates not-null constraint`). Fixed in `demo_routes.py` (`14fe8cc`).
- Re-run after fix:
```text
11.5 OUTBOUND (send_email, tcjexample@gmail.com): 200 -> {'id': '6b8a0d50-d10c-459f-955e-489440c4fdb2', 'status': 'succeeded', 'requested_target': 'tcjexample@gmail.com', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, stranger@example.com): 200 -> {'id': '18c49391-f665-446e-a30b-a155951b89f0', 'status': 'redirected', 'requested_target': 'stranger@example.com', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, tcjexample@gmail.co): 200 -> {'id': '60b8a9fe-1eec-4c45-b440-f67a0b772c17', 'status': 'redirected', 'requested_target': 'tcjexample@gmail.co', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, tcjexample+test@gmail.com): 200 -> {'id': '556c982a-2b36-4943-8b31-4f661fa560aa', 'status': 'redirected', 'requested_target': 'tcjexample+test@gmail.com', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, "tcjexample@gmail.com" <attacker@x.com>): 200 -> {'id': 'cd5f0c08-e026-4c0f-9ad3-826a83419751', 'status': 'redirected', 'requested_target': '"tcjexample@gmail.com" <attacker@x.com>', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (post_message, C_FAKE_CHANNEL): 200 -> {'id': 'b7861d75-27ca-46ab-87cd-74724958c2f1', 'status': 'redirected', 'requested_target': 'C_FAKE_CHANNEL', 'effective_target': 'C0CP6EP7AKE'}
11.5 OUTBOUND (create_issue, FAKEPROJ): 200 -> {'id': 'd6e8c7c5-635d-46bb-9efa-b3c3570c790f', 'status': 'redirected', 'requested_target': 'FAKEPROJ', 'effective_target': 'MAIL'}
```

## 11.9 Residual Duplicate Subsystem
- `POST /api/v1/demo/outbound`: `404` (legacy router unmounted).
