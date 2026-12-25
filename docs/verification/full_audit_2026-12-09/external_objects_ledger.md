# External Objects Ledger — Full Audit (2026-12-09)

Every real object created externally during Phases 4–6 and 11 is recorded here and deleted in Phase 18.D where supported.

| Created At | Provider | Object Type | External ID | Location / Target | Deleted? | Delete Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-12-09 19:20 | Gmail | Sent Email | `1a25b0e475dc0a43` | `tcjexample@gmail.com` | Pending (Phase 18.D) | — |
| 2026-12-09 19:26 | Gmail | Sent Email (bug repro before `ExecutorRequest.demo_session_id` fix) | `1a25b0e475dc0a43` / `1a25b0f5ba0f250c` | `stranger@example.com` (RFC2606 non-routable) | Pending (Phase 18.D) | — |
| 2026-12-09 19:26 | Google Calendar | Event | `39bfgneugk9hus9k87gu373jp69b1mad` | `tcjexample@gmail.com` (`primary`) | Yes | `DELETE` -> `204` |
| 2026-12-09 19:49 | Slack | Message | `1796824175.022319` | `C0CQSCSFJ7P` (`T0CP6A6DK0C`) | Yes | `chat.delete` -> `200 ok: True` |
| 2026-12-09 19:50 | Jira | Issue + Comment | `MAIL-2` (`10018`), comment `10001` | `https://tcjexample.atlassian.net` | Yes | `DELETE /rest/api/3/issue/MAIL-2` -> `204` |
