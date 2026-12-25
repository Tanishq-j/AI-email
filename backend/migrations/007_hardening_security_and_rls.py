import os
import sys
import psycopg2

def apply_migration():
    db_url = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/email_intelligence")
    sql_path = os.path.join(os.path.dirname(__file__), "007_hardening_security_and_rls.sql")
    with open(sql_path, "r", encoding="utf-8") as f:
        sql = f.read()

    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    try:
        cur = conn.cursor()
        cur.execute(sql)
        print("[Migration 007] Successfully applied RLS, database roles, and append-only audit log.")
    finally:
        conn.close()

if __name__ == "__main__":
    apply_migration()
