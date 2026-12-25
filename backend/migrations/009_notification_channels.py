"""
Migration 009: Notification Channels & Criticality Escalation (Spec 02b)
"""

from pathlib import Path
from app.database import get_system_connection

def run_migration():
    sql_path = Path(__file__).with_suffix(".sql")
    with open(sql_path, "r", encoding="utf-8") as f:
        sql = f.read()

    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        conn.commit()
        print("Migration 009 applied successfully.")
    finally:
        conn.close()

if __name__ == "__main__":
    run_migration()
