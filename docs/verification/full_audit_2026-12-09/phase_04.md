# Phase 4 — Gmail and Google Calendar, Live (Specs 02 / 07)

**Date:** 2026-12-09  
**Dedicated Test Account:** `tcjexample@gmail.com` (connection `38ffe008-bedf-4e79-9d4b-7588807ecb54`)  
**Status:** Done (live OAuth, refresh, `send_email`, poller, `freebusy_query`, `create_event`, delete, slots, attachment tests verified)

---

## 4.1 – 4.2 Connection & Token Refresh
- Real Google OAuth consent completed for `tcjexample@gmail.com` (`status='active'`, `6` scopes granted: `openid`, `userinfo.email`, `gmail.readonly`, `gmail.send`, `calendar.events`, `calendar.freebusy`).
```text
4.1 CONN: org=e076edea-b453-4bf8-bcea-2e2ebd92f049 acc_prefix=gAAAAABrGVsGtG... ref_prefix=gAAAAABrGVsGT0... scopes_count=6
4.2 REFRESHED_TOKEN: prefix=ya29... len=253
```

## 4.3 Live Gmail Poller
- Executed `poll_gmail_connection` against real `https://gmail.googleapis.com`:
```text
4.3 POLL_1: 1
4.3 POLL_2 (idempotent): 0
```

## 4.4, 4.8 Slots & Ingestion Unit/Attachment Checks
- `pytest tests/test_spec_02_slots.py tests/test_spec_02_ingestion.py`: `8 passed in 2.96s`.

## 4.7 `send_email` Live & Allowlist Bug Fix (`ISS-021`)
- Live `DirectExecutor.execute` (`send_email` to `tcjexample@gmail.com`):
```text
4.7 LIVE_SEND_EMAIL: 200 {'id': '1a25b0e475dc0a43', 'threadId': '1a25b0e475dc0a43', 'labelIds': ['UNREAD', 'SENT', 'INBOX']}
```
- **Blocker found & fixed (`ISS-021`, commit `4113bf3`):** `ExecutorRequest` lacked `demo_session_id` (silently dropped by Pydantic), and `executor.py` only checked `json_payload.get("to")` instead of decoding `raw` MIME `To`/`Cc`/`Bcc` headers. After fixing both:
```text
DEMO_ALLOWLIST_INTERCEPTED request_id=21d4e884-85bf-4102-8d5c-93d6773b56bc target=stranger@example.com redirected_to=tcjexample@gmail.com
AFTER_FIX_REDIRECT: 200 {'X-Demo-Allowlist': 'redirected'} {'status': 'redirected', 'requested_target': 'stranger@example.com', 'effective_target': 'tcjexample@gmail.com'}
```

## 4.8 Calendar Live & Double-Prefix Fix (`ISS-022`)
- Initial live Calendar calls failed with `404` because `PROVIDER_BASE_URLS["calendar"]` ended in `/calendar/v3` while `builders.py` also prefixed `/calendar/v3/...`. Fixed in `executor.py` (`4113bf3`).
- Re-run against real Google Calendar API (`Asia/Kolkata`):
```text
4.8 FREEBUSY: 200 ['primary']
4.8 CREATE_EVENT: 200 event_id= 39bfgneugk9hus9k87gu373jp69b1mad
4.8 DELETE_EVENT: 204
```

## 4.10 Redaction Check
```text
4.10 REDACTION: Contact me at secret@example.com or +1-555-0199 with Bearer [REDACTED_TOKEN]
```
