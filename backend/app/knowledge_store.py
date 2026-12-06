"""Where the bot's knowledge comes from: the knowledge_sections table, with the files as a fallback."""

import asyncio
import logging
import time

from . import db
from .prompt import format_sections, load_knowledge

log = logging.getLogger("thatme.knowledge")

CACHE_SECONDS = 60
_cache: dict = {"text": None, "expires": 0.0}


def clear_cache() -> None:
    _cache.update(text=None, expires=0.0)


def _from_database() -> str:
    rows = db.fetch_sections()
    if not rows:
        # Table exists but nothing has been imported yet: keep the bot working from the files.
        return load_knowledge()
    return format_sections([(title, body) for title, body, enabled in rows if enabled])


def _current() -> str:
    now = time.monotonic()
    if _cache["text"] is not None and now < _cache["expires"]:
        return _cache["text"]
    try:
        text = _from_database()
    except Exception:
        # Database unreachable: answer from the files instead of failing. Not cached, so it retries.
        log.exception("knowledge read failed; using the knowledge files")
        return load_knowledge()
    _cache.update(text=text, expires=now + CACHE_SECONDS)
    return text


async def current_knowledge() -> str:
    """The knowledge text for one reply. Runs the database read off the event loop."""
    return await asyncio.to_thread(_current)
