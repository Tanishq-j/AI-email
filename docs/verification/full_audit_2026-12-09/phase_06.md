# Phase 6 — Jira, Live (Specs 02 / 04 / 07)

**Date:** 2026-12-09  
**Dedicated Test Resource:** `https://tcjexample.atlassian.net`, project `MAIL`, connection `adaad158-881c-4915-92ae-49b92aec43e2`  
**Status:** Done

---

## 6.1 – 6.2 OAuth (3LO) & Concurrent Token Refresh
```text
6.1 JIRA_CONN: org=e076edea-b453-4bf8-bcea-2e2ebd92f049 label=https://tcjexample.atlassian.net cloud_id=b2688350-badf-479e-bf78-fd466f6e15d3 acc_prefix=gAAAAABrGVtwjV... ref_prefix=gAAAAABrGVtw9h... scopes=6
6.2 CONCURRENT_REFRESH: len1=2855 len2=2855 both_identical=True
```

## 6.4 – 6.5 `create_issue`, `add_comment` (ADF), Error Handling & Demo Allowlist
```text
6.4 CREATE_ISSUE: 201 {'id': '10018', 'key': 'MAIL-2', 'self': 'https://api.atlassian.com/ex/jira/b2688350-badf-479e-bf78-fd466f6e15d3/rest/api/3/issue/10018'}
6.5 ADD_COMMENT: 201 comment_id= 10001
6.4 DELETE_ISSUE: 204
6.4 JIRA_ALLOWLIST_REDIRECT: 200 {'X-Demo-Allowlist': 'redirected'} {'status': 'redirected', 'requested_target': 'UNAUTHPROJ', 'effective_target': 'MAIL'}
6.4 INVALID_PROJECT: 400 {'errorMessages': ["The target project doesn't exist or you don't have permission to create issues in it."], 'errors': {'project': "The target project doesn't exist or you don't have permission to create issues in it."}}
```

## 6.3 / 6.5 Webhook Token Verification & 6.6 Stored-Mode Privacy
- Invalid Jira webhook token tested in Phase 3.4: `POST /webhooks/jira/bad-tok -> 404`.
- Stored-mode encryption & RLS verified in Phase 2 (`test_spec_04_context.py` + `2.2` RLS matrix).
