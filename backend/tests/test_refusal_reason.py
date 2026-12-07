import pytest
from fastapi.testclient import TestClient

from app import db, knowledge_store, llm, main
from app.guard import reply_is_safe, unsafe_reason
from app.llm import LLMResult
from app.ratelimit import RateLimiter

SESSION_ID = "11111111-2222-4333-8444-555555555555"
KNOWLEDGE = [("Projects", "My site is https://github.com/example/listed-project", True)]


@pytest.fixture
def saved(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(db, "fetch_sections", lambda: KNOWLEDGE)
    monkeypatch.setattr(db, "save_message", lambda **kw: calls.append(kw))
    monkeypatch.setattr(main, "chat_limiter", RateLimiter(limit=1000, window_seconds=300))
    monkeypatch.setattr(main, "session_limiter", RateLimiter(limit=1000, window_seconds=300))
    monkeypatch.setenv("CONTACT_EMAIL", "anish@example.com")
    knowledge_store.clear_cache()
    return calls


def test_reason_names_each_kind_of_refusal():
    knowledge = "See https://github.com/example/listed-project"
    assert unsafe_reason("x" * 800, knowledge) == "too_long"
    assert unsafe_reason("KNOWLEDGE: secret", knowledge) == "leaked_rules"
    assert unsafe_reason("Try https://evil.example.com/steal", knowledge) == "unlisted_link:evil.example.com"
    assert unsafe_reason("Write to someone@elsewhere.org", knowledge) == "unlisted_email"


def test_listed_link_has_no_reason():
    knowledge = "See https://github.com/example/listed-project"
    assert unsafe_reason("Code: https://github.com/example/listed-project.", knowledge) is None
    assert reply_is_safe("Code: https://github.com/example/listed-project.", knowledge)


def test_reply_is_safe_agrees_with_the_reason():
    for reply in ["hello", "x" * 800, "https://evil.example.com", "a@b.org"]:
        assert reply_is_safe(reply) == (unsafe_reason(reply) is None)


def test_plain_reply_saves_the_reason(monkeypatch, saved):
    async def complete(messages):
        return LLMResult(text="Visit https://evil.example.com/steal now.", provider="groq", model="stub",
                         prompt_tokens=None, completion_tokens=None, fallback_used=False)

    monkeypatch.setattr(llm, "complete", complete)
    body = TestClient(main.app).post("/chat", json={"session_id": SESSION_ID, "message": "Projects?"}).json()
    assert body["outcome"] == "refused"
    assert saved[0]["outcome"] == "refused"
    assert saved[0]["error_type"] == "unsafe:unlisted_link:evil.example.com"


def test_streamed_reply_saves_the_reason(monkeypatch, saved):
    async def stream(messages, info):
        info.update(provider="groq", model="stub", fallback_used=False, prompt_tokens=None, completion_tokens=None)
        yield "Here is my site. "
        yield "Visit https://evil.example.com/steal now."

    monkeypatch.setattr(llm, "stream", stream)
    r = TestClient(main.app).post("/chat/stream", json={"session_id": SESSION_ID, "message": "Projects?"})
    assert r.status_code == 200
    assert saved[0]["outcome"] == "refused"
    assert saved[0]["error_type"] == "unsafe:unlisted_link:evil.example.com"


def test_answered_reply_saves_no_reason(monkeypatch, saved):
    async def complete(messages):
        return LLMResult(text="I built a chatbot.", provider="groq", model="stub",
                         prompt_tokens=None, completion_tokens=None, fallback_used=False)

    monkeypatch.setattr(llm, "complete", complete)
    TestClient(main.app).post("/chat", json={"session_id": SESSION_ID, "message": "What did you build?"})
    assert saved[0]["outcome"] == "answered"
    assert saved[0].get("error_type") is None
