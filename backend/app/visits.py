"""Anonymous visit counts for the public site: what is kept, and what is dropped."""

import os
import re
from datetime import UTC, date, datetime, timedelta, timezone

from . import db, notify

# Known bot and script names. "cubot" is a phone brand and is removed before the check.
BOT_NAMES = (
    "bot", "crawl", "spider", "headless", "lighthouse", "curl", "wget", "python", "facebookexternalhit",
    "httpx", "pingdom", "uptime",
)
COUNTRY_PATTERN = re.compile(r"^[A-Z]{2}$")
HOST_PATTERN = re.compile(r"^[a-z0-9.-]{1,200}$", re.IGNORECASE)
UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
IST = timezone(timedelta(hours=5, minutes=30))  # the time shown in a visit message
DEVICE_ICONS = {"desktop": "💻", "mobile": "📱", "tablet": "📱"}
# Names for the countries visitors are likeliest to come from. Others show their two-letter code.
COUNTRY_NAMES = {
    "AE": "United Arab Emirates", "AU": "Australia", "CA": "Canada", "DE": "Germany", "FR": "France",
    "GB": "United Kingdom", "IE": "Ireland", "IN": "India", "JP": "Japan", "NL": "Netherlands",
    "SG": "Singapore", "US": "United States",
}


def is_bot(user_agent: str) -> bool:
    if not user_agent:
        return True
    agent = user_agent.lower().replace("cubot", "")
    return any(name in agent for name in BOT_NAMES)


def from_our_site(origin: str) -> bool:
    """True only when the request comes from the site's own address (ALLOWED_ORIGINS)."""
    allowed = {o.strip().rstrip("/") for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()}
    return bool(origin) and origin.rstrip("/") in allowed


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


def country_label(code: str) -> str:
    if not code:
        return "🌍 Unknown country"
    # A flag emoji is the two letters written as regional indicator symbols.
    flag = "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in code)
    return f"{flag} {COUNTRY_NAMES.get(code, code)}"


def visit_text(country: str, device: str, source: str, when: datetime) -> str:
    """Telegram HTML. Safe unescaped: country, device and source are all checked before they get here."""
    local = when.astimezone(IST)
    return "\n".join([
        "🤖 <b>Someone opened your AI Twin</b>",
        "",
        f"{DEVICE_ICONS.get(device, DEVICE_ICONS['desktop'])} {device.capitalize()}",
        f"🔗 From: {source or 'a direct link'}",
        country_label(country),
        "",
        f"🕒 {local.day} {local:%b %Y, %H:%M} IST",
    ])


def count_visit(country: str, device: str, source: str, mine: bool) -> None:
    """Stores a visit and says so at once. My own visits are stored but never announced."""
    if db.record_visit(country, device, source, mine) and not mine:
        notify.send_visit_alert(visit_text(country, device, source, datetime.now(UTC)))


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
    day = (datetime.now(UTC) - timedelta(days=1)).date()
    if not db.claim_digest_day(day):
        return
    stats = db.digest_for(day)
    if stats["visits"] == 0:
        return
    notify.send_visit_digest(digest_text(day, stats))
