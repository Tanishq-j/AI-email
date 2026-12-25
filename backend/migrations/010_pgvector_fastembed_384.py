"""
Migration 010: pgvector vector(384) for FastEmbed bge-small-en-v1.5 (Spec 05V A1)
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
        print("Migration 010 applied successfully.")
    finally:
        conn.close()

if __name__ == "__main__":
    run_migration()
