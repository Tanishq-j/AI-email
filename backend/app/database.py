import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv
import redis

# Load environment variables from .env
load_dotenv()

import os
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional, Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv
import redis
import psycopg2
from psycopg2.extras import RealDictCursor

# Load environment variables from .env
load_dotenv()

# Database Connection URLs (Spec 05 §2.1)
DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@localhost:5433/email_intelligence")
SYSTEM_DATABASE_URL = (os.getenv("SYSTEM_DATABASE_URL") or DATABASE_URL)
MIGRATION_DATABASE_URL = (os.getenv("MIGRATION_DATABASE_URL") or DATABASE_URL)

# ContextVar for active request tenant context
_current_tenant_org_id: ContextVar[Optional[str]] = ContextVar("_current_tenant_org_id", default=None)

def set_current_tenant_org(org_id: Optional[str]):
    _current_tenant_org_id.set(str(org_id) if org_id else None)

def get_current_tenant_org() -> Optional[str]:
    return _current_tenant_org_id.get()

sqlalchemy_url = DATABASE_URL
if sqlalchemy_url.startswith("postgresql://"):
    sqlalchemy_url = sqlalchemy_url.replace("postgresql://", "postgresql+psycopg2://", 1)

engine = create_engine(sqlalchemy_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db_connection(org_id: Optional[str] = None):
    """
    Returns a connection for tenant-facing application code.
    Sets transaction tenant context if org_id is provided or active in ContextVar.
    """
    conn = psycopg2.connect(DATABASE_URL)
    active_org = org_id or _current_tenant_org_id.get()
    if active_org:
        cur = conn.cursor()
        cur.execute("SELECT set_config('app.current_org_id', %s, true);", (str(active_org),))
        cur.close()
    return conn

def get_system_connection():
    """
    Returns a connection for system-level, cross-tenant operations (maileo_system).
    Strictly allowlisted per docs/security/system_pool_usage.md.
    """
    return psycopg2.connect(SYSTEM_DATABASE_URL)

@contextmanager
def tenant_session(org_id: str):
    """
    Context manager for tenant-scoped operations (Spec 05 §2.2).
    Sets transaction-local app.current_org_id, yields connection, and auto-commits.
    """
    conn = psycopg2.connect(DATABASE_URL)
    token = _current_tenant_org_id.set(str(org_id))
    try:
        cur = conn.cursor()
        cur.execute("SELECT set_config('app.current_org_id', %s, true);", (str(org_id),))
        cur.close()
        yield conn
        if hasattr(conn, "commit"):
            conn.commit()
    except Exception:
        if hasattr(conn, "rollback"):
            conn.rollback()
        raise
    finally:
        _current_tenant_org_id.reset(token)
        conn.close()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Queue Connection (Redis)
REDIS_URL = (os.getenv("REDIS_URL") or "redis://localhost:6379/0")
_redis_client_instance = None

def get_redis_client():
    """
    Returns a live Redis client or None if Redis is unreachable.
    Fakeredis is strictly prohibited in production code (Spec 03V §1, Spec 06 §4).
    """
    global _redis_client_instance
    try:
        if _redis_client_instance is not None:
            _redis_client_instance.ping()
            return _redis_client_instance
    except Exception:
        _redis_client_instance = None

    try:
        client = redis.Redis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5
        )
        client.ping()
        _redis_client_instance = client
        return _redis_client_instance
    except Exception:
        _redis_client_instance = None
        return None

# Connection Verification for Test
if __name__ == "__main__":
    try:
        # Test Postgres
        with engine.connect() as connection:
            print("Successfully connected to Postgres DB.")
        
        # Test Redis
        r = get_redis_client()
        r.ping()
        print("Successfully connected to Redis queue.")
    except Exception as e:
        print(f"Error connecting to backend services: {e}")
