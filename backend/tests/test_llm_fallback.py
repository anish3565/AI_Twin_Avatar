import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, knowledge_store, llm, main
from app.llm import LLMResult
from app.ratelimit import RateLimiter

SESSION_ID = "11111111-2222-4333-8444-555555555555"
FALLBACK_ANSWER = "I built a chatbot that answers visitor questions."


def groq_down(*args, **kwargs):
    raise httpx.ConnectError("primary model unavailable")


async def groq_down_before_any_text(messages, info):
    # The primary model fails before it streams anything, which is when the fallback must take over.
    raise httpx.ConnectError("primary model unavailable")
    yield  # pragma: no cover - makes this an async generator


async def gemini_answers(messages):
    return LLMResult(
        text=FALLBACK_ANSWER, provider="gemini", model="gemini-test",
        prompt_tokens=None, completion_tokens=None, fallback_used=True,
    )


@pytest.fixture
def primary_fails(monkeypatch):
    """Make the primary (Groq) model fail for both complete() and stream(); Gemini answers."""
    monkeypatch.setattr(llm, "_groq", groq_down)
    monkeypatch.setattr(llm, "_groq_stream", groq_down_before_any_text)
    monkeypatch.setattr(llm, "_gemini", gemini_answers)


def test_complete_uses_fallback_when_primary_fails(primary_fails):
    result = _run(llm.complete([{"role": "user", "content": "What did you build?"}]))
    assert result.provider == "gemini"
    assert result.fallback_used is True
    assert result.text == FALLBACK_ANSWER


def test_stream_uses_fallback_when_primary_fails(primary_fails):
    info: dict = {}

    async def collect():
        return [delta async for delta in llm.stream([{"role": "user", "content": "What did you build?"}], info)]

    pieces = _run(collect())
    assert "".join(pieces) == FALLBACK_ANSWER
    assert info["provider"] == "gemini"
    assert info["fallback_used"] is True


def test_fallback_answer_reaches_chat_endpoint(primary_fails, monkeypatch):
    monkeypatch.setattr(db, "fetch_sections", lambda: [("Projects", "AI Twin Avatar", True)])
    knowledge_store.clear_cache()
    monkeypatch.setenv("CONTACT_EMAIL", "anish@example.com")
    monkeypatch.setattr(main, "chat_limiter", RateLimiter(limit=1000, window_seconds=300))
    saved: list[dict] = []
    monkeypatch.setattr(db, "save_message", lambda **kw: saved.append(kw))

    r = TestClient(main.app).post(
        "/chat/stream", json={"session_id": SESSION_ID, "message": "What did you build?"}
    )
    events = [json.loads(line) for line in r.text.splitlines() if line.strip()]
    end = events[-1]
    assert end["type"] == "end"
    assert end["outcome"] == "answered"
    assert end["reply"] == FALLBACK_ANSWER
    assert saved[0]["provider"] == "gemini"
    assert saved[0]["fallback_used"] is True


def _run(awaitable):
    import asyncio

    return asyncio.run(awaitable)
