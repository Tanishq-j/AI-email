"""
Migration 005: LLM Reliability, Usage Logging, and Degraded State (Spec 03b)
=============================================================================

Run with: python -m migrations.005_llm_reliability_and_usage
"""

import os
from pathlib import Path
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@127.0.0.1:5432/email_intelligence")


def run_migration(db_url: str = None):
    """Execute migration 005."""
    target_url = db_url or DATABASE_URL
    print("=" * 60)
    print("Migration 005: LLM Reliability & Usage (Spec 03b)")
    print(f"Connecting to: {target_url}")
    print("=" * 60)

    sql_file = Path(__file__).parent / "005_llm_reliability_and_usage.sql"
    with open(sql_file, "r", encoding="utf-8") as f:
        sql = f.read()

    conn = psycopg2.connect(target_url)
    conn.autocommit = True
    cursor = conn.cursor()

    try:
        print("Executing 005_llm_reliability_and_usage.sql...")
        cursor.execute(sql)
        print("=" * 60)
        print("✅ Migration 005 applied successfully!")
        print("=" * 60)
    except Exception as e:
        print(f"❌ Migration 005 failed: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()
