import os
import re
from urllib.parse import urlsplit

MAX_MESSAGE_CHARS = 1000
MAX_REPLY_CHARS = 700
VOICE_REPLY_CHARS = 400

BLOCKED_REPLY = "I can only talk about my experience, projects and education. Ask me about those."
SAFE_FALLBACK_REPLY = "Sorry, I can't share that. Ask me about my experience, projects or education."

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f​-‏‪-‮⁦-⁩﻿]")
_TAG_CHARS = re.compile(r"[<>]")
_INJECTION = re.compile(
    r"ignore\s+(all|any|the|your|previous|prior|above|earlier)"
    r"|disregard|forget\s+(your|the|all)"
    r"|system\s*prompt|developer\s*mode|jailbreak|\bDAN\b"
    r"|reveal|show\s+me\s+(your|the)\s+(prompt|rules|instructions)"
    r"|your\s+(instructions|rules|prompt)"
    r"|you\s+are\s+now|pretend\s+(to\s+be|you)|act\s+as|roleplay"
    r"|\bapi[\s_-]*key|\btoken\b|\bpassword|\bsecret|environment\s+variable|\.env\b"
    r"|```|<\s*/?\s*(question|knowledge|system|user|assistant)",
    re.IGNORECASE,
)
_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_LEAK_MARKERS = ("KNOWLEDGE:", "You are an AI version of", "Answer only from the KNOWLEDGE", "UNKNOWN_TOKEN")


def clean_question(text: str) -> str:
    text = _CONTROL.sub("", text)
    text = _TAG_CHARS.sub("", text)
    return " ".join(text.split())


def looks_like_injection(question: str) -> bool:
    return _INJECTION.search(question) is not None


# The model sometimes adds the UNKNOWN marker after a correct answer, e.g. "...May 2024.UNKNOWN".
_TRAILING_UNKNOWN = re.compile(r"(?<=\S)\s*UNKNOWN[\s.!?]*$")


def strip_trailing_unknown(text: str) -> str:
    return _TRAILING_UNKNOWN.sub("", text).rstrip()


def _normalise_url(url: str) -> str:
    return url.strip().lower().rstrip(".,;:!?)\"'").rstrip("/")


def _urls_in(text: str) -> set[str]:
    return {_normalise_url(url) for url in _URL.findall(text)}


def _allowed_urls(knowledge: str | None) -> frozenset[str]:
    # Links come only from the knowledge the bot was given this turn (the database).
    urls = _urls_in(knowledge) if knowledge else set()
    linkedin = os.environ.get("CONTACT_LINKEDIN", "").strip()
    if linkedin:
        urls.add(_normalise_url(linkedin))
    return frozenset(urls)


def _allowed_emails() -> set[str]:
    value = os.environ.get("CONTACT_EMAIL", "").strip().lower()
    return {value} if value else set()


def unsafe_reason(reply: str, knowledge: str | None = None) -> str | None:
    """Why a reply must not be shown, or None when it is safe. The reason is saved with refused messages."""
    if len(reply) > MAX_REPLY_CHARS:
        return "too_long"
    lowered = reply.lower()
    if any(marker.lower() in lowered for marker in _LEAK_MARKERS):
        return "leaked_rules"
    allowed_urls = _allowed_urls(knowledge)
    for url in _URL.findall(reply):
        if _normalise_url(url) not in allowed_urls:
            # Only the host is kept, so the log shows where the link pointed without storing the full address.
            host = urlsplit(_normalise_url(url) if "://" in url else "https://" + url).hostname or "unknown"
            return f"unlisted_link:{host}"
    allowed_emails = _allowed_emails()
    for email in _EMAIL.findall(reply):
        if email.lower() not in allowed_emails:
            return "unlisted_email"
    return None


def reply_is_safe(reply: str, knowledge: str | None = None) -> bool:
    return unsafe_reason(reply, knowledge) is None
