"""
Idempotency Module for Maileo
==============================

This module handles idempotency for EXECUTE requests to prevent duplicate actions.

As per Spec 01:
- Every EXECUTE request carries an idempotency_key
- n8n workflows check this before executing
- Returns previous result if key exists
- Prevents duplicate sends if Python retries after timeout
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime
from typing import Optional, Dict, Any

DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@127.0.0.1:5432/email_intelligence")


def check_idempotency(idempotency_key: str) -> Optional[Dict[str, Any]]:
    """
    Check if an action with this idempotency_key has already been executed.
    
    Returns the previous result if found, None if not found.
    """
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute(
            """
            SELECT request_id, status, result, created_at
            FROM idempotency_records
            WHERE idempotency_key = %s
            """,
            (idempotency_key,)
        )
        
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if row:
            return {
                "request_id": row["request_id"],
                "status": row["status"],
                "result": row["result"],
                "created_at": row["created_at"]
            }
        return None
        
    except Exception as e:
        print(f"Error checking idempotency: {e}")
        return None


def record_idempotency(
    idempotency_key: str,
    request_id: str,
    status: str,
    result: Optional[Dict[str, Any]] = None
) -> bool:
    """
    Record an idempotency entry after executing an action.
    
    Returns True if successful, False if failed.
    """
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor()
        
        cursor.execute(
            """
            INSERT INTO idempotency_records (idempotency_key, request_id, status, result)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (idempotency_key, request_id, status, result)
        )
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        print(f"Error recording idempotency: {e}")
        return False


def cleanup_old_idempotency_records(days: int = 30) -> int:
    """
    Clean up idempotency records older than specified days.
    
    Returns the number of records deleted.
    """
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor()
        
        cursor.execute(
            """
            DELETE FROM idempotency_records
            WHERE created_at < NOW() - INTERVAL '%s days'
            """,
            (days,)
        )
        
        deleted = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        
        return deleted
        
    except Exception as e:
        print(f"Error cleaning up idempotency records: {e}")
        return 0
