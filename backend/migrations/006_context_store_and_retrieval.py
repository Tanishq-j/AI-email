"""
Migration 006: Context Store, Ingestion & Retrieval (Spec 04 §6)
=================================================================
Creates context_sources, context_documents, context_chunks, context_links,
context_inbox, webhook_endpoints, context_daily_counters, user_context_settings,
and extends email_actions with context_refs and context_status.
"""

import os
import psycopg2

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")


def run_migration():
    print("Running migration 006: Context Store, Ingestion & Retrieval...")
    sql_path = os.path.join(os.path.dirname(__file__), "006_context_store_and_retrieval.sql")
    with open(sql_path, "r", encoding="utf-8") as f:
        sql = f.read()

    conn = psycopg2.connect(DATABASE_URL)
    try:
        cur = conn.cursor()
        cur.execute(sql)
        conn.commit()
        print("✅ Migration 006 completed successfully!")
    except Exception as e:
        conn.rollback()
        print(f"❌ Migration 006 failed: {e}")
        raise e
    finally:
        conn.close()


if __name__ == "__main__":
    run_migration()
