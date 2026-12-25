# Phase 5 — Slack, Live (Specs 02 / 04 / 07)

**Date:** 2026-12-09  
**Dedicated Test Resource:** Workspace `Tcj` (`T0CP6A6DK0C`), channel `C0CQSCSFJ7P` (`DEMO_SLACK_CHANNEL_ID`), connection `336adabc-a10c-4291-9ed3-c0119e5b6aa6`  
**Status:** Done

---

## 5.1 Install / OAuth Flow
- Real Slack OAuth completed (`status='active'`, `8` scopes granted).
```text
5.1 SLACK_CONN: org=e076edea-b453-4bf8-bcea-2e2ebd92f049 team_id=T0CP6A6DK0C label=Tcj acc_prefix=gAAAAABrGVsi6I... scopes=8
5.1 TOKEN_OK: prefix=xoxb-... len=59
```

## 5.2 Event Delivery & Signature Verification
- Tested live against `http://127.0.0.1:8000/webhooks/slack/events` with real `SLACK_SIGNING_SECRET`:
```text
5.2 SLACK_SIG: valid=200 ({'challenge': 'audit_chal_52'}) bad_sig=401 missing=400 old_ts=400
```

## 5.4 `post_message` Live & Double-Prefix Fix (`ISS-023`)
- Initial `DirectExecutor.execute` returned `404` because `PROVIDER_BASE_URLS["slack"]` ended in `/api` while `build_slack_post_message` used `/api/chat.postMessage`. Fixed in `executor.py`.
- Re-run live:
```text
5.4 SLACK_POST_MESSAGE: 200 {'ok': True, 'channel': 'C0CQSCSFJ7P', 'ts': '1796824175.022319', ...}
5.4 SLACK_CHAT_DELETE: 200 True
```
- Demo allowlist redirect for out-of-allowlist channel:
```text
5.4 SLACK_ALLOWLIST_REDIRECT: 200 {'X-Demo-Allowlist': 'redirected'} {'status': 'redirected', 'requested_target': 'C_UNAUTHORIZED_999', 'effective_target': 'C0CP6EP7AKE'}
```

## 5.5 Transient-Mode Privacy & 5.7 Abuse Cases
```text
5.5/5.7 SLACK_EVENTS: transient_ev=200 unknown_team=200 oversize=413
5.5 SLACK_CONTEXT_CHUNKS_COUNT: 0
```
