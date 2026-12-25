"""
Migration 004: Async Job Queue, Dead Letters & Pipeline Idempotency (Spec 03)
=============================================================================

Implements Spec 03 §5 schema changes:
- Adds next_poll_at and index to gmail_sync_state
- Adds status, attempts, last_error, created_at, updated_at to ingested_messages
- Adds provider_message_id, processing_status, processing_error and unique index to email_actions
- Adds queued_at and next_attempt_at to action_requests
- Creates task_failures table for dead-letter recording

Run with: python -m migrations.004_async_job_queue
"""

import os
from pathlib import Path
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@127.0.0.1:5432/email_intelligence")


def run_migration(db_url: str = None):
    """Execute migration 004."""
    target_url = db_url or DATABASE_URL
    print("=" * 60)
    print("Migration 004: Async Job Queue (Spec 03)")
    print(f"Connecting to: {target_url}")
    print("=" * 60)

    sql_file = Path(__file__).parent / "004_async_job_queue.sql"
    with open(sql_file, "r", encoding="utf-8") as f:
        sql = f.read()

    conn = psycopg2.connect(target_url)
    conn.autocommit = True
    cursor = conn.cursor()

    try:
        print("Executing 004_async_job_queue.sql...")
        cursor.execute(sql)
        print("=" * 60)
        print("✅ Migration 004 applied successfully!")
        print("=" * 60)
    except Exception as e:
        print(f"❌ Migration 004 failed: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()
