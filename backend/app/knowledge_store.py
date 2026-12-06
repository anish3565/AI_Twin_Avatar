"""Where the bot's knowledge comes from: the knowledge_sections table."""

import asyncio
import logging
import time

from . import db
from .prompt import format_sections

log = logging.getLogger("thatme.knowledge")

CACHE_SECONDS = 60
_cache: dict = {"text": None, "expires": 0.0}


def clear_cache() -> None:
    _cache.update(text=None, expires=0.0)


def _from_database() -> str:
    rows = db.fetch_sections()
    # No enabled sections means the bot has nothing to answer from, so it says it does not know.
    return format_sections([(title, body) for title, body, enabled in rows if enabled])


def _current() -> str:
    now = time.monotonic()
    if _cache["text"] is not None and now < _cache["expires"]:
        return _cache["text"]
    try:
        text = _from_database()
    except Exception:
        # Database unreachable: no knowledge for this reply. Not cached, so the next reply retries.
        log.exception("knowledge read failed; the bot has no knowledge for this reply")
        return ""
    _cache.update(text=text, expires=now + CACHE_SECONDS)
    return text


async def current_knowledge() -> str:
    """The knowledge text for one reply. Runs the database read off the event loop."""
    return await asyncio.to_thread(_current)
