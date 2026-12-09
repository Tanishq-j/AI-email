"""
Async/Sync Bridge for Celery Workers (Spec 03 §4.1)
===================================================

Maintains a single persistent asyncio event loop per Celery worker process.
Allows synchronous Celery tasks to call async services (httpx, asyncio locks)
without spawning a new event loop per task.
"""

import asyncio
from typing import Coroutine, Any, Optional
from celery.signals import worker_process_init, worker_process_shutdown

_loop: Optional[asyncio.AbstractEventLoop] = None


@worker_process_init.connect
def _init_worker_loop(**kwargs):
    """Signal handler: create event loop when Celery child worker forks/spawns."""
    global _loop
    try:
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    except Exception:
        pass


@worker_process_shutdown.connect
def _shutdown_worker_loop(**kwargs):
    """Signal handler: clean up worker event loop on shutdown."""
    global _loop
    if _loop is not None and not _loop.is_closed():
        try:
            _loop.close()
        except Exception:
            pass
        _loop = None


def get_worker_loop() -> asyncio.AbstractEventLoop:
    """Return the persistent event loop for the current thread/process."""
    global _loop
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    return _loop


def run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """
    Execute an async coroutine synchronously using the worker's persistent event loop.
    Reuses connection pools and async clients across tasks.
    If called from within an already running event loop (e.g., eager mode under pytest),
    runs the coroutine safely in a worker thread.
    """
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None

    if current_loop and current_loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(lambda: asyncio.run(coro)).result()

    loop = get_worker_loop()
    return loop.run_until_complete(coro)
