import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import admin, db

ADMIN_PATH = admin.ADMIN_PREFIX
VISIT_ID = "11111111-2222-4333-8444-555555555555"


@pytest.fixture
def client(monkeypatch):
    """Admin routes with the login check replaced: the cookie "good" counts as a logged-in admin."""
    monkeypatch.setenv("ADMIN_PASSWORD", "a-long-test-password")
    monkeypatch.setenv("ADMIN_SECRET", "x" * 40)
    monkeypatch.setattr(admin, "_session_email", lambda token: "owner@example.com" if token == "good" else None)
    app = FastAPI()
    app.include_router(admin.router, prefix=f"/{ADMIN_PATH}")
    return TestClient(app)


def logged_in() -> dict:
    return {"Cookie": f"{admin.COOKIE_NAME}=good"}


def test_data_routes_need_a_session(client):
    for path in ("/api/visitors", f"/api/visitors/{VISIT_ID}/messages", "/api/metrics", "/api/usage"):
        assert client.get(f"/{ADMIN_PATH}{path}").status_code == 401


def test_visitors_lists_visits_with_paging(monkeypatch, client):
    seen = {}

    def fake_list(limit, offset):
        seen.update(limit=limit, offset=offset)
        return [{"id": VISIT_ID, "name": "Recruiter", "company": "Acme", "message_count": 2}]

    monkeypatch.setattr(db, "list_visitor_sessions", fake_list)
    monkeypatch.setattr(db, "count_sessions", lambda: 7)
    res = client.get(f"/{ADMIN_PATH}/api/visitors?limit=10&offset=20", headers=logged_in())
    assert res.status_code == 200
    assert res.json()["total"] == 7
    assert res.json()["sessions"][0]["company"] == "Acme"
    assert seen == {"limit": 10, "offset": 20}


def test_visitors_paging_limits_are_enforced(client):
    res = client.get(f"/{ADMIN_PATH}/api/visitors?limit=500", headers=logged_in())
    assert res.status_code == 422


def test_visit_messages_rejects_a_malformed_id(monkeypatch, client):
    monkeypatch.setattr(db, "session_messages", lambda sid: pytest.fail("database must not be queried"))
    res = client.get(f"/{ADMIN_PATH}/api/visitors/not-a-uuid/messages", headers=logged_in())
    assert res.status_code == 404


def test_visit_messages_returns_the_conversation(monkeypatch, client):
    monkeypatch.setattr(db, "session_messages", lambda sid: [{"question": "What do you do?", "outcome": "answered"}])
    res = client.get(f"/{ADMIN_PATH}/api/visitors/{VISIT_ID}/messages", headers=logged_in())
    assert res.json()["messages"][0]["question"] == "What do you do?"


def test_days_must_be_between_1_and_365(client):
    for path in ("/api/metrics", "/api/usage"):
        assert client.get(f"/{ADMIN_PATH}{path}?days=0", headers=logged_in()).status_code == 422
        assert client.get(f"/{ADMIN_PATH}{path}?days=366", headers=logged_in()).status_code == 422


def test_metrics_returns_totals_and_questions(monkeypatch, client):
    monkeypatch.setattr(db, "outcome_totals", lambda days: {"questions": 4, "answered": 3, "unknown": 1})
    monkeypatch.setattr(db, "question_metrics", lambda days, limit: [{"question": "Salary?", "asked": 2}])
    res = client.get(f"/{ADMIN_PATH}/api/metrics?days=7", headers=logged_in()).json()
    assert res["days"] == 7
    assert res["totals"]["unknown"] == 1
    assert res["questions"][0]["question"] == "Salary?"


def test_usage_adds_up_each_provider(monkeypatch, client):
    daily = [
        {"day": "2026-12-06", "provider": "groq", "requests": 10, "tokens": 500, "errors": 1, "fallbacks": 0},
        {"day": "2026-12-07", "provider": "groq", "requests": 5, "tokens": 250, "errors": 0, "fallbacks": 2},
        {"day": "2026-12-07", "provider": "gemini", "requests": 2, "tokens": 90, "errors": 0, "fallbacks": 2},
    ]
    monkeypatch.setattr(db, "usage_daily", lambda days: daily)
    res = client.get(f"/{ADMIN_PATH}/api/usage?days=30", headers=logged_in()).json()
    by = {row["provider"]: row for row in res["by_provider"]}
    assert by["groq"] == {"provider": "groq", "requests": 15, "tokens": 750, "errors": 1, "fallbacks": 2}
    assert by["gemini"]["requests"] == 2
    assert res["by_provider"][0]["provider"] == "groq"
    assert res["daily"] == daily

