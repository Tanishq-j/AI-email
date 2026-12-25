import psycopg2

def setup():
    conn = psycopg2.connect("postgresql://postgres:admin@localhost:5432/postgres")
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'user'")
    if not cur.fetchone():
        cur.execute("CREATE ROLE \"user\" WITH LOGIN PASSWORD 'password' SUPERUSER;")
        print("Created role 'user'")
    else:
        cur.execute("ALTER ROLE \"user\" WITH PASSWORD 'password' SUPERUSER;")
        print("Role 'user' updated with password 'password'")

    cur.execute("SELECT 1 FROM pg_database WHERE datname = 'email_intelligence'")
    if not cur.fetchone():
        cur.execute("CREATE DATABASE email_intelligence OWNER \"user\";")
        print("Created database 'email_intelligence'")
    else:
        print("Database 'email_intelligence' already exists")

    cur.close()
    conn.close()

if __name__ == "__main__":
    setup()
