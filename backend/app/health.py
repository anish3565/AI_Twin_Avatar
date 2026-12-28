"""Health checks for the public status checker. Replies never include error text."""

import asyncio
import logging
import time

from . import db

log = logging.getLogger("twin.health")

CHECK_TIMEOUT_SECONDS = 5
CACHE_SECONDS = 5
_cache: dict[str, tuple[bool, float]] = {}


def clear_cache() -> None:
    _cache.clear()


def _database_ok_sync() -> bool:
    try:
        db.ping()
    except Exception:
        log.exception("health: database check failed")
        return False
    return True


async def database_ok() -> bool:
    """True when the database answers a trivial query within the timeout. The result is cached briefly."""
    now = time.monotonic()
    cached = _cache.get("db")
    if cached is not None and now < cached[1]:
        return cached[0]
    try:
        ok = await asyncio.wait_for(asyncio.to_thread(_database_ok_sync), CHECK_TIMEOUT_SECONDS)
    except TimeoutError:
        log.warning("health: database check timed out")
        ok = False
    _cache["db"] = (ok, now + CACHE_SECONDS)
    return ok
