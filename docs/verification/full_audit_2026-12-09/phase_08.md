# Phase 8 — Queue, Workers, Scheduling (Spec 03) — Full Regression

**Date:** 2026-12-09  
**Status:** Done (R1–R10 live scenarios, Beat schedule inventory, `test_spec_03_queue.py` 16/16 Verified; 8.6 30-min soak test noted as Not executed in this interactive pass)

---

## 8.1 Step 4R Live Queue Scenarios (R1–R10)
- Executed `scripts/run_step4r_scenarios.py` (`EXIT=0`):
```text
"R1": {"status": "Verified", "first_executed": "r1-critical-task-URGENT-1796824290", "critical_task": "r1-critical-task-URGENT-1796824290"}
"R2": {"status": "Verified", "provider_calls": 1, "final_status": "outcome_unknown"}
"R3": {"status": "Verified", "total_claimed": 3, "overlap": []}
"R4": {"status": "Verified", "marker_found": false, "sample_payload": ""}
"R5": {"status": "Verified", "visibility_timeout": 7200, "max_countdown": 600}
"R6": {"status": "Verified", "aof_preserved_count": 4}
"R7": {"status": "Verified", "action_id": "3b1ef037-f45f-4078-af2e-98eed47e2080", "final_status": "succeeded"}
"R8": {"status": "Verified", "org_b_latency_sec": 3.03, "org_b_status": "failed"}
"R9": {"status": "Verified", "failure_id": "0411bdaa-8291-4a34-bb08-7f4c12e67a42", "task_name": "app.queue.tasks.maintenance.deliberate_failure", "exception_type": "RuntimeError", "open_failures": 2938}
"R10": {"status": "Verified", "outage_status_code": 503, "recovered_status_code": 200}
```
- Note from R10: `backend/app/idempotency.py` logs `relation "idempotency_records" does not exist` (`ISS-024`), while `action_requests` enforces `(organization_id, idempotency_key)` uniqueness in Postgres.

## 8.2 Beat Schedule Inventory & Unit Suite
```text
  tick_gmail_polls: task=app.queue.tasks.maintenance.tick_gmail_polls schedule=20.0 options={'queue': 'maintenance'}
  sweep_stuck_work: task=app.queue.tasks.maintenance.sweep_stuck_work schedule=60.0 options={'queue': 'maintenance'}
  worker_heartbeat: task=app.queue.tasks.maintenance.worker_heartbeat schedule=30.0 options={'queue': 'maintenance'}
```
- `pytest tests/test_spec_03_queue.py --tb=short -q`: `16 passed, 1 warning in 3.18s`.
