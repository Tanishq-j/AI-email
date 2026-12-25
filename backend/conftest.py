import os
import sys
from pathlib import Path
import pytest

# Add project root to sys.path so deploy scripts and tests can import each other
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# For automated test suite, default test environment overrides
os.environ.setdefault("ALLOW_INPROCESS_LOCK_FALLBACK", "true")
os.environ.setdefault("TOKEN_ENCRYPTION_KEY", "V1iXNK9jxQ0Lu2G3TM8xtGfAFVpwQW-LK7ir8om_3U0=")
os.environ["MAX_ACTIVE_GOOGLE_CONNECTIONS"] = "1000"

from app.queue.celery_app import celery_app
import app.database as app_db
import app.broker.locks as app_locks

@pytest.fixture(autouse=True)
def configure_celery_for_tests():
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield

@pytest.fixture(autouse=True)
def fallback_redis_for_tests(monkeypatch):
    """If real Redis is not reachable on localhost:6379, provide isolated fakeredis in tests only."""
    import redis
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    real_redis_available = False
    try:
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=0.1)
        client.ping()
        real_redis_available = True
    except Exception:
        pass

    if not real_redis_available:
        import fakeredis
        fake_server = fakeredis.FakeServer()
        fake_client = fakeredis.FakeRedis(server=fake_server, decode_responses=True)
        monkeypatch.setattr(app_db, "_redis_client_instance", fake_client)
        # Ensure locks.py uses in-process asyncio lock during async test runs
        monkeypatch.setattr(app_locks, "_redis_client", None)
        monkeypatch.setattr(app_locks, "_redis_checked", True)
    yield

