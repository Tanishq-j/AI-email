"""
Migration 003: Platform Connections, n8n Executors, Action Requests & Ingestion (Spec 02)
========================================================================================

Implements Spec 02 §7 schema changes:
- Drops obsolete Spec 01 tables
- Creates platform_connections with constraints and indexes
- Creates provisioned_workflows
- Creates credential_provisioning_log
- Creates action_requests with indexes
- Creates gmail_sync_state
- Creates ingested_messages
- Creates system_settings
- Adds user_id and source_connection_id to email_actions and draft_replies

Run with: python -m migrations.003_connections_and_actions
"""

import os
from pathlib import Path
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@127.0.0.1:5432/email_intelligence")


def run_migration(db_url: str = None):
    """Execute migration 003."""
    target_url = db_url or DATABASE_URL
    print("=" * 60)
    print("Migration 003: Connections & Actions (Spec 02)")
    print(f"Connecting to: {target_url}")
    print("=" * 60)

    sql_file = Path(__file__).parent / "003_connections_and_actions.sql"
    with open(sql_file, "r", encoding="utf-8") as f:
        sql = f.read()

    conn = psycopg2.connect(target_url)
    conn.autocommit = True
    cursor = conn.cursor()

    try:
        print("Executing 003_connections_and_actions.sql...")
        cursor.execute(sql)
        print("=" * 60)
        print("✅ Migration 003 applied successfully!")
        print("=" * 60)
        return True
    except Exception as e:
        print(f"❌ Migration 003 failed: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()
