import logging
import os
from html import escape

import httpx

logger = logging.getLogger(__name__)
# A bot token is part of Telegram's address, and httpx logs every address it calls.
logging.getLogger("httpx").setLevel(logging.WARNING)

TELEGRAM_URL = "https://api.telegram.org/bot{token}/sendMessage"
FIELDS = (
    ("Name", "name"),
    ("Company", "company"),
    ("Role", "role"),
    ("Hiring for", "hiring_for"),
    ("Email", "email"),
    ("LinkedIn", "linkedin_url"),
)


def _reason(error: Exception) -> str:
    """What went wrong without the error's own text, which carries the address and so the token."""
    if isinstance(error, httpx.HTTPStatusError):
        return f"status {error.response.status_code}"
    return type(error).__name__


def format_lead(visitor: dict) -> str:
    """Telegram HTML. The values are typed by the visitor, so each one is escaped."""
    lines = ["👤 <b>New visitor identified</b>", ""]
    for label, key in FIELDS:
        value = visitor.get(key)
        if value:
            lines.append(f"<b>{label}:</b> {escape(str(value), quote=False)}")
    return "\n".join(lines)


def send_lead_alert(visitor: dict) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        r = httpx.post(
            TELEGRAM_URL.format(token=token),
            json={"chat_id": chat_id, "text": format_lead(visitor), "parse_mode": "HTML"},
            timeout=10,
        )
        r.raise_for_status()
    except Exception as error:
        logger.error("Telegram lead alert failed: %s", _reason(error))


def send_visit_alert(text: str) -> None:
    _send_to_visit_bot(text, "alert", parse_mode="HTML")


def send_visit_digest(text: str) -> None:
    _send_to_visit_bot(text, "digest")


def _send_to_visit_bot(text: str, what: str, **extra: str) -> None:
    # Separate bot and chat from the lead alerts, so visit counts never mix with leads.
    token = os.environ.get("VISIT_ALERT_BOT_TOKEN")
    chat_id = os.environ.get("VISIT_ALERT_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        r = httpx.post(
            TELEGRAM_URL.format(token=token),
            json={"chat_id": chat_id, "text": text, **extra},
            timeout=10,
        )
        r.raise_for_status()
    except Exception as error:
        logger.error("Telegram visit %s failed: %s", what, _reason(error))
