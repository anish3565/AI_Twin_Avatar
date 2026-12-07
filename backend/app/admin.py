"""Admin page for the bot's knowledge sections.

The page lives at /admin. The password and the emailed code protect it, not the path.
Login is one shared password (ADMIN_PASSWORD), an emailed six-digit code, and a signed, HttpOnly cookie that expires after a few hours.
If any of ADMIN_PASSWORD, ADMIN_SECRET or the email settings are missing, none of these routes exist.
"""

import hashlib
import hmac
import os
import re
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import db, knowledge_store, llm, mailer
from .admin_page import PAGE_HTML, PAGE_JS
from .guard import BLOCKED_REPLY, clean_question, looks_like_injection, reply_is_safe, strip_trailing_unknown
from .prompt import UNKNOWN_TOKEN, build_messages
from .ratelimit import RateLimiter

COOKIE_NAME = "tw_admin"
SESSION_SECONDS = 8 * 60 * 60
CHALLENGE_COOKIE = "tw_admin_challenge"
CODE_MINUTES = 10
MAX_CODE_TRIES = 5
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


def _sign(value: str) -> str:
    key = _env("ADMIN_SECRET").encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def _session_token(session_id: str) -> str:
    return f"{session_id}.{_sign(session_id)}"


def _session_is_valid(token: str | None) -> bool:
    # The signature proves the cookie came from us; the database row proves the session was not logged out.
    if not token or "." not in token:
        return False
    session_id, signature = token.split(".", 1)
    if not hmac.compare_digest(signature, _sign(session_id)):
        return False
    return db.admin_session_exists(session_id)


def require_admin(request: Request) -> None:
    if not _session_is_valid(request.cookies.get(COOKIE_NAME)):
        raise HTTPException(status_code=401, detail="Log in first.")


def require_json(request: Request) -> None:
    # Browsers cannot send JSON from another site without a permission check, so this blocks cross-site posts.
    if "application/json" not in request.headers.get("content-type", ""):
        raise HTTPException(status_code=415, detail="Send JSON.")


def _client_key(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=200)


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
    """Step 1: the password. On success a six-digit code is emailed and the browser gets a short-lived challenge."""
    if not login_limiter.allow(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in 15 minutes.")
    expected = _env("ADMIN_PASSWORD").encode()
    if not hmac.compare_digest(body.password.encode(), expected):
        raise HTTPException(status_code=401, detail="Wrong password.")
    challenge_id = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.create_admin_login_code(challenge_id, _code_hash(challenge_id, code), CODE_MINUTES)
    try:
        mailer.send_admin_code(code, CODE_MINUTES)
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
    stored_hash, tries = row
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
    response = JSONResponse({"ok": True}, headers=PAGE_HEADERS)
    response.delete_cookie(CHALLENGE_COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    session_id = secrets.token_urlsafe(32)
    db.create_admin_session(session_id, SESSION_SECONDS)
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
    if text.upper().startswith(UNKNOWN_TOKEN):
        return TestOut(outcome="unknown", reply="The bot would say it does not know this.", provider=result.provider)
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
