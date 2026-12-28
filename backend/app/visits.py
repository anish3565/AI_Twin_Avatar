"""Anonymous visit counts for the public site: what is kept, and what is dropped."""

import re
from datetime import date, datetime, timedelta, timezone

from . import db, notify

# User agents of crawlers, previews, uptime checks and command-line tools. Their visits are not counted.
BOT_PATTERN = re.compile(
    r"bot|crawl|spider|slurp|headless|curl|wget|httpx|python-requests|preview|monitor|uptime|lighthouse|pingdom|facebookexternalhit",
    re.IGNORECASE,
)
COUNTRY_PATTERN = re.compile(r"^[A-Z]{2}$")
HOST_PATTERN = re.compile(r"^[a-z0-9.-]{1,200}$", re.IGNORECASE)
UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)


def is_bot(user_agent: str) -> bool:
    return not user_agent or bool(BOT_PATTERN.search(user_agent))


def device_of(user_agent: str) -> str:
    agent = user_agent.lower()
    if "ipad" in agent or "tablet" in agent:
        return "tablet"
    if "mobi" in agent or "android" in agent or "iphone" in agent:
        return "mobile"
    return "desktop"


def country_of(header: str) -> str:
    # Set by the hosting platform from the connection: a two-letter country code, nothing finer.
    return header if COUNTRY_PATTERN.match(header or "") else ""


def source_of(value: str) -> str | None:
    """Returns the host the visitor came from, '' if none, or None if the value is not a host name."""
    if not value:
        return ""
    return value if HOST_PATTERN.match(value) else None


def valid_visit_id(value: str | None) -> bool:
    return bool(value and UUID_PATTERN.match(value))


def digest_text(day: date, stats: dict) -> str:
    minutes, seconds = divmod(int(stats["average_seconds"]), 60)
    lines = [
        f"AI Twin visits for {day.isoformat()} (UTC)",
        f"Visitors: {stats['visits']}",
        f"Average time on screen: {minutes}m {seconds}s" if stats["timed"] else "Average time on screen: no data",
        "Devices: " + _tally(stats["devices"]),
        "Countries: " + _tally(stats["countries"]),
        "Sources: " + _tally(stats["sources"]),
        "Modes tried: " + _tally(stats["modes"]),
    ]
    return "\n".join(lines)


def _tally(counts: list[tuple[str, int]]) -> str:
    return ", ".join(f"{name or 'Unknown'} {count}" for name, count in counts) or "none"


def send_yesterday_digest() -> None:
    """Sends yesterday's digest once, on the first counted visit of today (UTC)."""
    day = (datetime.now(timezone.utc) - timedelta(days=1)).date()
    if not db.claim_digest_day(day):
        return
    stats = db.digest_for(day)
    if stats["visits"] == 0:
        return
    notify.send_visit_digest(digest_text(day, stats))
