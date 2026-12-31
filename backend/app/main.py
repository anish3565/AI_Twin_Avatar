import json
import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.background import BackgroundTask

from . import admin, db, health, llm, visits
from .guard import (
    BLOCKED_REPLY,
    MAX_MESSAGE_CHARS,
    MAX_REPLY_CHARS,
    SAFE_FALLBACK_REPLY,
    VOICE_REPLY_CHARS,
    clean_question,
    looks_like_injection,
    strip_trailing_unknown,
    unsafe_reason,
)
from .notify import send_lead_alert
from .knowledge_store import current_knowledge
from .prompt import (
    FALLBACK_DECISION_CHARS,
    OUT_OF_SCOPE_TOKEN,
    UNKNOWN_TOKEN,
    build_messages,
    fallback_kind,
)
from .ratelimit import RateLimiter

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

MAX_BODY_BYTES = 4096
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}
session_limiter = RateLimiter(limit=10, window_seconds=300)
chat_limiter = RateLimiter(limit=20, window_seconds=300)
visit_limiter = RateLimiter(limit=30, window_seconds=300)

app = FastAPI(title="Twin API", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",") if origin],
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def harden(request: Request, call_next):
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "Request too large."}, status_code=413)
    response = await call_next(request)
    # Set defaults only, so the admin page can send its own Content-Security-Policy.
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


if admin.admin_enabled():
    app.include_router(admin.router, prefix=f"/{admin.ADMIN_PREFIX}")


def contact_line() -> str:
    options = [v for v in (os.environ.get("CONTACT_EMAIL"), os.environ.get("CONTACT_LINKEDIN")) if v]
    if not options:
        return ""
    return "You can reach Anish at " + " or ".join(options) + "."


OUT_OF_SCOPE_REPLY = "I'm primarily designed to answer questions about Anish's professional background."
UNCLEAR_REPLY = "Sorry, I didn't quite catch that. Could you repeat it?"


def fallback_outcome(kind: str) -> tuple[str, str, str | None]:
    """Returns (outcome, reply, error_type) for a reply the model marked with a fallback token.

    Only a real knowledge gap is stored as "unknown" (and logged for review). Out-of-scope and
    unclear messages are stored as "refused" with a reason, because the database only allows
    the four existing outcomes.
    """
    if kind == UNKNOWN_TOKEN:
        reply = f"I don't have that specific detail in my knowledge base, but Anish can clarify it directly. {contact_line()}"
        return "unknown", reply.strip(), None
    if kind == OUT_OF_SCOPE_TOKEN:
        return "refused", OUT_OF_SCOPE_REPLY, "out_of_scope"
    return "refused", UNCLEAR_REPLY, "unclear"


def client_key(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_code: str | None = Field(default=None, max_length=64)


class SessionOut(BaseModel):
    session_id: str


class VisitorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    name: str = Field(min_length=1, max_length=120)
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    hiring_for: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    linkedin_url: str | None = Field(default=None, max_length=300, pattern=r"^https://(www\.)?linkedin\.com/\S*$")
    consent: Literal[True]

    @field_validator("name", "company", "role", "hiring_for")
    @classmethod
    def clean_required(cls, value: str) -> str:
        cleaned = clean_question(value)
        if not cleaned:
            raise ValueError("field is empty")
        return cleaned

    @field_validator("email", "linkedin_url")
    @classmethod
    def strip(cls, value: str | None) -> str | None:
        return value.strip() if value else None


class VisitorOut(BaseModel):
    saved: bool


class HistoryTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=400)

    @field_validator("content")
    @classmethod
    def sanitize(cls, value: str) -> str:
        cleaned = clean_question(value)
        if not cleaned:
            raise ValueError("content is empty")
        return cleaned


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    voice: bool = False
    mode: Literal["avatar", "voice", "text"] | None = None
    history: list[HistoryTurn] = Field(default_factory=list, max_length=4)

    @field_validator("message")
    @classmethod
    def sanitize(cls, value: str) -> str:
        cleaned = clean_question(value)
        if not cleaned:
            raise ValueError("message is empty")
        return cleaned


def resolve_mode(body: ChatIn) -> str:
    # The mode the visitor was in when they asked. Old clients send only `voice`.
    return body.mode or ("voice" if body.voice else "text")


def is_spoken(mode: str, voice: bool) -> bool:
    # Avatar and voice modes read the reply aloud, so they get the short spoken reply.
    return voice or mode in ("avatar", "voice")


def recent_turns(body: ChatIn) -> list[dict]:
    return [
        {"role": turn.role, "content": turn.content}
        for turn in body.history
        if not (turn.role == "user" and looks_like_injection(turn.content))
    ]


class ChatOut(BaseModel):
    message_id: str
    reply: str
    outcome: str


@app.get("/health")
def health_backend() -> JSONResponse:
    return JSONResponse({"status": "ok"}, status_code=200)


@app.get("/health/db")
async def health_db() -> JSONResponse:
    if await health.database_ok():
        return JSONResponse({"status": "ok"}, status_code=200)
    return JSONResponse({"status": "down"}, status_code=503)


@app.post("/session", response_model=SessionOut)
def start_session(body: SessionIn, request: Request, background: BackgroundTasks) -> SessionOut:
    if not session_limiter.allow(client_key(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
    session_id = str(uuid.uuid4())
    background.add_task(db.safe, db.create_session, session_id, body.invite_code)
    return SessionOut(session_id=session_id)


@app.post("/visitor", response_model=VisitorOut)
def save_visitor(body: VisitorIn, request: Request, background: BackgroundTasks) -> VisitorOut:
    if not session_limiter.allow(client_key(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
    visitor = body.model_dump(include={"name", "email", "company", "role", "hiring_for", "linkedin_url"})
    try:
        db.link_visitor(body.session_id, visitor)
    except LookupError:
        raise HTTPException(status_code=404, detail="Session not found.")
    except Exception:
        raise HTTPException(status_code=503, detail="Could not save your details. Please try again.")
    background.add_task(send_lead_alert, visitor)
    return VisitorOut(saved=True)


class VisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["visit", "time"]
    visit_id: str | None = Field(default=None, max_length=36)
    seconds: int = Field(default=0, ge=0, le=14400)
    modes: list[Literal["text", "voice", "avatar"]] = Field(default_factory=list, max_length=3)
    source: str = Field(default="", max_length=200)
    mine: bool = False


@app.post("/visit", status_code=204)
def record_visit(body: VisitIn, request: Request, background: BackgroundTasks) -> Response:
    user_agent = request.headers.get("user-agent", "")
    # Dropped requests get the same 204 as counted ones, so a bot cannot tell it was dropped.
    if visits.is_bot(user_agent) or not visits.from_our_site(request.headers.get("origin", "")):
        return Response(status_code=204)
    if not visit_limiter.allow(client_key(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
    source = visits.source_of(body.source)
    if source is None:
        raise HTTPException(status_code=400, detail="Invalid source.")
    country = visits.country_of(request.headers.get("x-vercel-ip-country", ""))
    device = visits.device_of(user_agent)
    if body.kind == "visit":
        background.add_task(db.safe, visits.count_visit, country, device, source, body.mine)
        if not body.mine:
            background.add_task(db.safe, visits.send_yesterday_digest)
        return Response(status_code=204)
    if not visits.valid_visit_id(body.visit_id):
        raise HTTPException(status_code=400, detail="Invalid visit id.")
    background.add_task(
        db.safe, db.record_visit_time, body.visit_id, body.seconds, body.modes, country, device, source, body.mine
    )
    return Response(status_code=204)


@app.post("/chat", response_model=ChatOut)
async def chat(body: ChatIn, request: Request, background: BackgroundTasks) -> ChatOut:
    if not chat_limiter.allow(client_key(request)):
        raise HTTPException(status_code=429, detail="Too many messages. Please try again in a few minutes.")

    started = time.perf_counter()
    message_id = str(uuid.uuid4())
    question = body.message
    mode = resolve_mode(body)
    spoken = is_spoken(mode, body.voice)
    provider = model = None
    prompt_tokens = completion_tokens = None
    fallback_used = False
    error_type = None

    if spoken:
        background.add_task(db.safe, db.mark_voice_used, body.session_id)

    if looks_like_injection(question):
        outcome, reply = "refused", BLOCKED_REPLY
    else:
        try:
            knowledge = await current_knowledge()
            result = await llm.complete(build_messages(question, knowledge, voice=spoken, history=recent_turns(body)))
            provider, model = result.provider, result.model
            prompt_tokens, completion_tokens = result.prompt_tokens, result.completion_tokens
            fallback_used = result.fallback_used
            text = strip_trailing_unknown(result.text.strip())
            kind = fallback_kind(text)
            if kind:
                outcome, reply, error_type = fallback_outcome(kind)
            elif (reason := unsafe_reason(text, knowledge)):
                outcome, reply = "refused", SAFE_FALLBACK_REPLY
                error_type = f"unsafe:{reason}"
            else:
                if spoken:
                    text = trim_to_limit(text, VOICE_REPLY_CHARS)
                if text:
                    outcome, reply = "answered", text
                else:
                    outcome, reply = "refused", SAFE_FALLBACK_REPLY
        except Exception as exc:
            outcome = "error"
            error_type = type(exc).__name__
            reply = f"Sorry, I couldn't answer right now. {contact_line()}".strip()

    total_ms = int((time.perf_counter() - started) * 1000)
    background.add_task(
        db.safe,
        db.save_message,
        message_id=message_id,
        session_id=body.session_id,
        question=question,
        reply=reply,
        outcome=outcome,
        mode=mode,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_ms=total_ms,
        fallback_used=fallback_used,
        error_type=error_type,
    )
    return ChatOut(message_id=message_id, reply=reply, outcome=outcome)


SENTENCE_END = re.compile(r"[.!?]\s+|\n+")


def _line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def _complete_sentences(buffer: str) -> tuple[list[str], str]:
    sentences = []
    start = 0
    for match in SENTENCE_END.finditer(buffer):
        # Keep the whitespace after each sentence, so line breaks survive when the pieces are joined.
        sentence = buffer[start:match.end()].lstrip()
        if sentence.strip():
            sentences.append(sentence)
        start = match.end()
    return sentences, buffer[start:]


def trim_to_limit(text: str, limit: int) -> str:
    """Keep whole sentences from the start of a spoken reply while they fit within the limit."""
    sentences, rest = _complete_sentences(text)
    if rest.strip():
        sentences.append(rest.strip())
    kept: list[str] = []
    for sentence in sentences:
        sentence = sentence.strip()
        if len(" ".join([*kept, sentence])) > limit:
            break
        kept.append(sentence)
    return " ".join(kept)


def _accept(sentences: list[str], spoken: list[str], limit: int, knowledge: str) -> tuple[list[str], str]:
    """Returns the accepted sentences and "ok", "full" (stop at the spoken limit) or "unsafe:<reason>"."""
    accepted = []
    for sentence in sentences:
        reason = unsafe_reason(sentence, knowledge)
        if reason:
            return accepted, f"unsafe:{reason}"
        if len(" ".join([*spoken, sentence])) > limit:
            return accepted, "full"
        spoken.append(sentence)
        accepted.append(sentence)
    return accepted, "ok"


async def _stream_events(question: str, state: dict) -> AsyncIterator[str]:
    spoken: list[str] = []
    knowledge = ""  # set once the knowledge is read; empty means no links are allowed
    pending = ""
    full = ""
    decided = False
    stopped = False  # True once the spoken reply has reached its limit
    limit = VOICE_REPLY_CHARS if state["voice"] else MAX_REPLY_CHARS
    try:
        if looks_like_injection(question):
            state.update(outcome="refused", reply=BLOCKED_REPLY)
        else:
            knowledge = await current_knowledge()
            messages = build_messages(question, knowledge, voice=state["voice"], history=state["history"])
            async with aclosing(llm.stream(messages, state)) as deltas:
                async for delta in deltas:
                    full += delta
                    pending += delta
                    if not decided:
                        if len(full.strip()) < FALLBACK_DECISION_CHARS:
                            continue
                        decided = True
                        kind = fallback_kind(full)
                        if kind:
                            outcome, reply, error_type = fallback_outcome(kind)
                            state.update(outcome=outcome, reply=reply, error_type=error_type)
                            break
                    if not stopped:
                        complete, pending = _complete_sentences(pending)
                        accepted, status = _accept(complete, spoken, limit, knowledge)
                        for sentence in accepted:
                            yield _line({"type": "sentence", "text": sentence})
                        if status.startswith("unsafe"):
                            state.update(outcome="refused", reply=SAFE_FALLBACK_REPLY, error_type=status)
                            break
                        stopped = status == "full"

            kind = fallback_kind(full) if state["outcome"] is None and not decided else None
            if kind:
                outcome, reply, error_type = fallback_outcome(kind)
                state.update(outcome=outcome, reply=reply, error_type=error_type)

            if state["outcome"] is None and not stopped:
                final_text = strip_trailing_unknown(pending.strip())
                accepted, status = _accept([final_text] if final_text else [], spoken, limit, knowledge)
                for sentence in accepted:
                    yield _line({"type": "sentence", "text": sentence})
                if status.startswith("unsafe") or (status == "full" and not spoken):
                    # A first sentence over the spoken limit is refused as too long.
                    reason = status if status.startswith("unsafe") else "unsafe:too_long"
                    state.update(outcome="refused", reply=SAFE_FALLBACK_REPLY, error_type=reason)
            if state["outcome"] is None:
                if not spoken:
                    state.update(outcome="error", error_type="EmptyReply", reply=f"Sorry, I couldn't answer right now. {contact_line()}".strip())
                else:
                    state.update(outcome="answered", reply="".join(spoken).strip())
    except Exception as exc:
        state.update(
            outcome="error",
            error_type=type(exc).__name__,
            reply=f"Sorry, I couldn't answer right now. {contact_line()}".strip(),
        )

    state["total_ms"] = int((time.perf_counter() - state["started"]) * 1000)
    yield _line({
        "type": "end",
        "message_id": state["message_id"],
        "outcome": state["outcome"],
        "reply": state["reply"],
    })


async def _record_first_byte(chunks: AsyncIterator[str], state: dict) -> AsyncIterator[str]:
    """Pass the stream through, noting how long the first part of the reply took to leave the server."""
    async for chunk in chunks:
        if "ttft_ms" not in state:
            state["ttft_ms"] = int((time.perf_counter() - state["started"]) * 1000)
        yield chunk


def _save_streamed(state: dict) -> None:
    db.safe(
        db.save_message,
        message_id=state["message_id"],
        session_id=state["session_id"],
        question=state["question"],
        reply=state.get("reply"),
        outcome=state.get("outcome") or "error",
        mode=state["mode"],
        provider=state.get("provider"),
        model=state.get("model"),
        prompt_tokens=state.get("prompt_tokens"),
        completion_tokens=state.get("completion_tokens"),
        total_ms=state.get("total_ms"),
        fallback_used=state.get("fallback_used", False),
        error_type=state.get("error_type"),
        ttft_ms=state.get("ttft_ms"),
    )
    if state["voice"]:
        db.safe(db.mark_voice_used, state["session_id"])


@app.post("/chat/stream")
async def chat_stream(body: ChatIn, request: Request) -> StreamingResponse:
    if not chat_limiter.allow(client_key(request)):
        raise HTTPException(status_code=429, detail="Too many messages. Please try again in a few minutes.")
    mode = resolve_mode(body)
    state = {
        "message_id": str(uuid.uuid4()),
        "session_id": body.session_id,
        "question": body.message,
        "mode": mode,
        "voice": is_spoken(mode, body.voice),
        "history": recent_turns(body),
        "started": time.perf_counter(),
        "outcome": None,
        "reply": None,
    }
    return StreamingResponse(
        _record_first_byte(_stream_events(body.message, state), state),
        media_type="application/x-ndjson",
        background=BackgroundTask(_save_streamed, state),
    )
