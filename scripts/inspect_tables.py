import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.database import get_db_connection

def main():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' 
        ORDER BY table_name;
    """)
    tables = [row[0] for row in cur.fetchall()]
    print(f"Total tables: {len(tables)}")
    for t in tables:
        cur.execute("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position;
        """, (t,))
        cols = cur.fetchall()
        col_names = [c[0] for c in cols]
        has_org = ('organization_id' in col_names) or (t == 'organizations')
        print(f"TABLE: {t:<30} | HAS_ORG: {str(has_org):<5} | COLS: {', '.join(col_names[:6])}")
    conn.close()

if __name__ == "__main__":
    main()
