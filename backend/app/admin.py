"""Admin page for the bot's knowledge sections, visitors and admin access.

The page lives at /admin. Each admin signs in with email and password, then with a six-digit code emailed to them.
The owner (ADMIN_EMAIL, ADMIN_PASSWORD) can invite other admins, revoke them and delete them.
Invited admins get a temporary password by email, and must choose their own password after their first sign-in.
If any of ADMIN_PASSWORD, ADMIN_SECRET or the email settings are missing, none of these routes exist.
"""

import hashlib
import hmac
import os
import re
import secrets
from typing import Literal

from html import escape

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import db, knowledge_store, llm, mailer, passwords
from .admin_page import PAGE_HTML, PAGE_JS
from .guard import BLOCKED_REPLY, clean_question, looks_like_injection, reply_is_safe, strip_trailing_unknown
from .prompt import UNKNOWN_TOKEN, build_messages, fallback_kind
from .ratelimit import RateLimiter

COOKIE_NAME = "tw_admin"
SESSION_SECONDS = 8 * 60 * 60
CHALLENGE_COOKIE = "tw_admin_challenge"
CODE_MINUTES = 10
MAX_CODE_TRIES = 5
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PAGE_HEADERS = {
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
}

login_limiter = RateLimiter(limit=5, window_seconds=900)
code_limiter = RateLimiter(limit=20, window_seconds=900)
test_limiter = RateLimiter(limit=30, window_seconds=600)
password_limiter = RateLimiter(limit=10, window_seconds=900)

router = APIRouter()


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


ADMIN_PREFIX = _env("ADMIN_PATH").strip("/") or "admin"


def admin_enabled() -> bool:
    """True when the admin page is configured. Otherwise none of its routes are mounted."""
    if not (_env("ADMIN_PASSWORD") and _env("ADMIN_SECRET")):
        return False
    # The second step needs email. Without it the admin page stays off rather than allowing password-only login.
    return mailer.mail_configured()


def _owner_email() -> str:
    return _env("ADMIN_EMAIL").lower()


def _sign(value: str) -> str:
    key = _env("ADMIN_SECRET").encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def _session_token(session_id: str) -> str:
    return f"{session_id}.{_sign(session_id)}"


def _session_email(token: str | None) -> str | None:
    # The signature proves the cookie came from us; the database row proves the session was not logged out.
    if not token or "." not in token:
        return None
    session_id, signature = token.split(".", 1)
    if not hmac.compare_digest(signature, _sign(session_id)):
        return None
    return db.admin_session_email(session_id)


def _current_email(request: Request) -> str:
    email = _session_email(request.cookies.get(COOKIE_NAME))
    if not email:
        raise HTTPException(status_code=401, detail="Log in first.")
    return email


def require_admin(request: Request) -> None:
    _current_email(request)


def require_owner(request: Request) -> None:
    if _current_email(request) != _owner_email():
        raise HTTPException(status_code=403, detail="Only the owner can manage admin access.")


def require_json(request: Request) -> None:
    # Browsers cannot send JSON from another site without a permission check, so this blocks cross-site posts.
    if "application/json" not in request.headers.get("content-type", ""):
        raise HTTPException(status_code=415, detail="Send JSON.")


def _client_key(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


def _normalize_email(raw: str) -> str:
    email = raw.strip().lower()
    if len(email) > 254 or not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class EmailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)


class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class SectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=4000)
    enabled: bool = True


class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[0-9]{6}$")


def _code_hash(challenge_id: str, code: str) -> str:
    return hmac.new(_env("ADMIN_SECRET").encode(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _password_ok(email: str, password: str) -> bool:
    """The owner's password is ADMIN_PASSWORD until the owner changes it in the app; after that the stored hash is used."""
    if email == _owner_email():
        stored = db.active_admin_password_hash(email)
        if stored:
            return passwords.verify_password(password, stored)
        return hmac.compare_digest(password.encode(), _env("ADMIN_PASSWORD").encode())
    return passwords.verify_password(password, db.active_admin_password_hash(email))


def _invite_text(email: str, temporary_password: str) -> tuple[str, str]:
    """Plain-text and HTML versions of the invite. The HTML version bolds each label on its own line."""
    link = _env("ADMIN_URL")
    text = (
        "You can view the admin dashboard.\n\n"
        f"Link: {link}\n\n"
        f"Email: {email}\n\n"
        f"Temporary password: {temporary_password}\n\n"
        "Sign in with this email and temporary password. A login code will be sent to this email. "
        "You can change your password later on the Password tab.\n\n"
        "If you did not expect this email, ignore it."
    )
    html = (
        "<p>You can view the admin dashboard.</p>"
        f"<p><strong>Link:</strong> <a href=\"{escape(link)}\">{escape(link)}</a></p>"
        f"<p><strong>Email:</strong> {escape(email)}</p>"
        f"<p><strong>Temporary password:</strong> {escape(temporary_password)}</p>"
        "<p>Sign in with this email and temporary password. A login code will be sent to this email. "
        "You can change your password later on the Password tab.</p>"
        "<p>If you did not expect this email, ignore it.</p>"
    )
    return text, html


class TestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)


class TestOut(BaseModel):
    outcome: Literal["answered", "unknown", "refused", "error"]
    reply: str
    provider: str | None


@router.get("/", response_class=HTMLResponse)
async def page() -> HTMLResponse:
    return HTMLResponse(PAGE_HTML, headers=PAGE_HEADERS)


@router.get("/app.js")
async def script() -> Response:
    return Response(PAGE_JS, media_type="application/javascript", headers=PAGE_HEADERS)


@router.post("/api/login", dependencies=[Depends(require_json)])
async def login(body: LoginIn, request: Request) -> JSONResponse:
    """Step 1: email and password. On success a six-digit code is emailed and the browser gets a short-lived challenge."""
    if not login_limiter.allow(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in 15 minutes.")
    email = _normalize_email(body.email)
    if not _password_ok(email, body.password):
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    challenge_id = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.create_admin_login_code(challenge_id, _code_hash(challenge_id, code), CODE_MINUTES, email)
    try:
        mailer.send_admin_code(code, CODE_MINUTES, to=email)
    except Exception:
        db.delete_admin_login_code(challenge_id)
        raise HTTPException(status_code=503, detail="Could not send the login code. Try again later.")
    response = JSONResponse({"step": "code"}, headers=PAGE_HEADERS)
    response.set_cookie(
        CHALLENGE_COOKIE,
        challenge_id,
        max_age=CODE_MINUTES * 60,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    return response


@router.post("/api/login/code", dependencies=[Depends(require_json)])
async def login_code(body: CodeIn, request: Request) -> JSONResponse:
    """Step 2: the emailed code. A correct code starts the admin session."""
    if not code_limiter.allow(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in 15 minutes.")
    challenge_id = request.cookies.get(CHALLENGE_COOKIE, "")
    if not challenge_id:
        raise HTTPException(status_code=401, detail="Log in with your password first.")
    row = db.count_admin_login_attempt(challenge_id)
    if row is None:
        raise HTTPException(status_code=401, detail="That code has expired. Log in again.")
    stored_hash, tries, email = row
    if tries > MAX_CODE_TRIES:
        db.delete_admin_login_code(challenge_id)
        raise HTTPException(status_code=429, detail="Too many wrong codes. Log in again.")
    if not hmac.compare_digest(_code_hash(challenge_id, body.code), stored_hash):
        left = MAX_CODE_TRIES - tries
        if left <= 0:
            db.delete_admin_login_code(challenge_id)
            raise HTTPException(status_code=429, detail="Too many wrong codes. Log in again.")
        raise HTTPException(status_code=401, detail=f"Wrong code. {left} {'try' if left == 1 else 'tries'} left.")
    db.delete_admin_login_code(challenge_id)
    # Access can be revoked between the two steps.
    if email != _owner_email() and not db.admin_may_log_in(email):
        raise HTTPException(status_code=401, detail="This login is no longer allowed.")
    response = JSONResponse({"ok": True}, headers=PAGE_HEADERS)
    response.delete_cookie(CHALLENGE_COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    session_id = secrets.token_urlsafe(32)
    db.create_admin_session(session_id, SESSION_SECONDS, email)
    db.record_admin_login(email)
    response.set_cookie(
        COOKIE_NAME,
        _session_token(session_id),
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    return response


@router.post("/api/logout")
async def logout(request: Request) -> JSONResponse:
    token = request.cookies.get(COOKIE_NAME, "")
    if "." in token:
        db.delete_admin_session(token.split(".", 1)[0])
    response = JSONResponse({"ok": True}, headers=PAGE_HEADERS)
    response.delete_cookie(COOKIE_NAME, path="/", secure=True, httponly=True, samesite="strict")
    return response


@router.get("/api/me", dependencies=[Depends(require_admin)])
async def me(request: Request) -> dict:
    email = _current_email(request)
    return {"ok": True, "email": email, "owner": email == _owner_email()}


@router.post("/api/password", dependencies=[Depends(require_admin), Depends(require_json)])
async def change_password(body: PasswordIn, request: Request) -> dict:
    """Any signed-in admin, including the owner, can change their own password when they choose. The current password is required."""
    email = _current_email(request)
    if not password_limiter.allow(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in 15 minutes.")
    if not _password_ok(email, body.current_password):
        raise HTTPException(status_code=401, detail="The current password is wrong.")
    if len(body.new_password) < passwords.MIN_LENGTH:
        raise HTTPException(status_code=400, detail=f"Use at least {passwords.MIN_LENGTH} characters.")
    db.save_admin_password(email, passwords.hash_password(body.new_password))
    return {"ok": True}


@router.get("/api/access", dependencies=[Depends(require_owner)])
async def access_list() -> dict:
    return {"admins": [a for a in db.list_admin_users() if a["email"] != _owner_email()]}


@router.post("/api/access", dependencies=[Depends(require_owner), Depends(require_json)])
async def access_invite(body: EmailIn) -> dict:
    """Add an admin and email them a temporary password. They choose their own password after signing in."""
    email = _normalize_email(body.email)
    if email == _owner_email():
        raise HTTPException(status_code=400, detail="That is the owner email.")
    if not _env("ADMIN_URL"):
        raise HTTPException(status_code=503, detail="Set ADMIN_URL in the environment settings first.")
    temporary = secrets.token_urlsafe(12)
    if not db.invite_admin_user(email, passwords.hash_password(temporary)):
        raise HTTPException(status_code=409, detail="This email is already an admin.")
    try:
        text, html = _invite_text(email, temporary)
        mailer.send_email(email, "You can view the admin dashboard", text, html)
    except Exception:
        db.soft_delete_admin_user(email)
        raise HTTPException(status_code=503, detail="Could not send the invite email. Try again later.")
    return {"ok": True, "email": email}


@router.post("/api/access/revoke", dependencies=[Depends(require_owner), Depends(require_json)])
async def access_revoke(body: EmailIn) -> dict:
    email = _normalize_email(body.email)
    if not db.set_admin_revoked(email, True):
        raise HTTPException(status_code=404, detail="Admin not found.")
    return {"ok": True}


@router.post("/api/access/restore", dependencies=[Depends(require_owner), Depends(require_json)])
async def access_restore(body: EmailIn) -> dict:
    email = _normalize_email(body.email)
    if not db.set_admin_revoked(email, False):
        raise HTTPException(status_code=404, detail="Admin not found.")
    return {"ok": True}


@router.post("/api/access/delete", dependencies=[Depends(require_owner), Depends(require_json)])
async def access_delete(body: EmailIn) -> dict:
    """Soft delete: the row and its history stay, but the admin can no longer log in."""
    email = _normalize_email(body.email)
    if not db.soft_delete_admin_user(email):
        raise HTTPException(status_code=404, detail="Admin not found.")
    return {"ok": True}


@router.get("/api/sections", dependencies=[Depends(require_admin)])
async def sections(request: Request) -> dict:
    return {"sections": db.list_sections()}


@router.post("/api/sections", dependencies=[Depends(require_admin), Depends(require_json)])
async def create(body: SectionIn, request: Request) -> dict:
    section_id = db.create_section(clean_question(body.title), body.body.strip(), body.enabled)
    knowledge_store.clear_cache()
    return {"id": section_id}


@router.put("/api/sections/{section_id}", dependencies=[Depends(require_admin), Depends(require_json)])
async def update(section_id: str, body: SectionIn, request: Request) -> dict:
    if not db.update_section(section_id, clean_question(body.title), body.body.strip(), body.enabled):
        raise HTTPException(status_code=404, detail="Section not found.")
    knowledge_store.clear_cache()
    return {"ok": True}


@router.delete("/api/sections/{section_id}", dependencies=[Depends(require_admin), Depends(require_json)])
async def delete(section_id: str, request: Request) -> dict:
    if not db.delete_section(section_id):
        raise HTTPException(status_code=404, detail="Section not found.")
    knowledge_store.clear_cache()
    return {"ok": True}


@router.get("/api/sections/{section_id}/history", dependencies=[Depends(require_admin)])
async def history(section_id: str, request: Request) -> dict:
    return {"versions": db.list_history(section_id)}


@router.post("/api/sections/{section_id}/restore/{history_id}", dependencies=[Depends(require_admin), Depends(require_json)])
async def restore(section_id: str, history_id: str, request: Request) -> dict:
    if not db.restore_version(section_id, history_id):
        raise HTTPException(status_code=404, detail="Version not found.")
    knowledge_store.clear_cache()
    return {"ok": True}


@router.post("/api/test", response_model=TestOut, dependencies=[Depends(require_admin), Depends(require_json)])
async def test_question(body: TestIn, request: Request) -> TestOut:
    """Answer a question with the live sections, without saving anything to the visitor tables."""
    if not test_limiter.allow(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many test questions. Try again in a few minutes.")
    question = clean_question(body.question)
    if looks_like_injection(question):
        return TestOut(outcome="refused", reply=BLOCKED_REPLY, provider=None)
    knowledge = await knowledge_store.current_knowledge()
    try:
        result = await llm.complete(build_messages(question, knowledge))
    except Exception:
        return TestOut(outcome="error", reply="The model could not answer right now.", provider=None)
    text = strip_trailing_unknown(result.text.strip())
    kind = fallback_kind(text)
    if kind == UNKNOWN_TOKEN:
        return TestOut(outcome="unknown", reply="The bot would say it does not know this.", provider=result.provider)
    if kind:
        return TestOut(outcome="refused", reply="The bot would ask for a rephrase or say the question is out of scope.", provider=result.provider)
    if not reply_is_safe(text, knowledge):
        return TestOut(outcome="refused", reply="The reply guard would block this answer.", provider=result.provider)
    return TestOut(outcome="answered", reply=text, provider=result.provider)


UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


@router.get("/api/visitors", dependencies=[Depends(require_admin)])
async def visitors(limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0)) -> dict:
    return {
        "sessions": db.list_visitor_sessions(limit, offset),
        "total": db.count_sessions(),
    }


@router.get("/api/visitors/{session_id}/messages", dependencies=[Depends(require_admin)])
async def visitor_messages(session_id: str) -> dict:
    if not UUID_PATTERN.match(session_id):
        raise HTTPException(status_code=404, detail="Visit not found.")
    return {"messages": db.session_messages(session_id)}


@router.get("/api/metrics", dependencies=[Depends(require_admin)])
async def metrics(days: int = Query(default=30, ge=1, le=365)) -> dict:
    return {
        "days": days,
        "totals": db.outcome_totals(days),
        "questions": db.question_metrics(days, 200),
    }


@router.get("/api/visits", dependencies=[Depends(require_admin)])
async def visits_summary() -> dict:
    # The owner's numbers: visitors, and my own visits listed separately. Neither is in the other's totals.
    return {"visitors": db.visit_summary(False), "mine": db.visit_summary(True)}


@router.get("/api/usage", dependencies=[Depends(require_admin)])
async def usage(days: int = Query(default=30, ge=1, le=365)) -> dict:
    daily = db.usage_daily(days)
    by_provider: dict[str, dict] = {}
    for row in daily:
        total = by_provider.setdefault(
            row["provider"], {"provider": row["provider"], "requests": 0, "tokens": 0, "errors": 0, "fallbacks": 0}
        )
        for key in ("requests", "tokens", "errors", "fallbacks"):
            total[key] += row[key]
    return {
        "days": days,
        "daily": daily,
        "by_provider": sorted(by_provider.values(), key=lambda t: -t["requests"]),
    }
