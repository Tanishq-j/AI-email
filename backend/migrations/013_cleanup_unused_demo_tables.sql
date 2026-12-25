-- Migration 013: Drop superseded legacy demo tables (Phase 18 approved Class 3 cleanup)
DROP TABLE IF EXISTS demo_items CASCADE;
DROP TABLE IF EXISTS llm_call_log CASCADE;
