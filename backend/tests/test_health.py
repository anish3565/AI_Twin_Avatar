import time

import pytest
from app import db, health, main
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fresh_cache():
    health.clear_cache()
    yield
    health.clear_cache()


@pytest.fixture
def client():
    return TestClient(main.app)


def test_backend_health_is_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_database_health_is_ok_when_query_works(monkeypatch, client):
    monkeypatch.setattr(db, "ping", lambda: None)
    r = client.get("/health/db")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_database_failure_is_down_without_error_text(monkeypatch, client):
    def broken():
        raise RuntimeError("postgresql://user:hunter2@db.internal.example:5432/app refused")

    monkeypatch.setattr(db, "ping", broken)
    r = client.get("/health/db")
    assert r.status_code == 503
    assert r.json() == {"status": "down"}
    for secret in ("hunter2", "db.internal", "postgresql", "refused"):
        assert secret not in r.text


def test_missing_database_setting_is_down(monkeypatch, client):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    r = client.get("/health/db")
    assert r.status_code == 503
    assert r.json() == {"status": "down"}


def test_slow_database_times_out_as_down(monkeypatch, client):
    monkeypatch.setattr(health, "CHECK_TIMEOUT_SECONDS", 0.05)

    def slow():
        time.sleep(0.5)

    monkeypatch.setattr(db, "ping", slow)
    r = client.get("/health/db")
    assert r.status_code == 503
    assert r.json() == {"status": "down"}


def test_database_answer_is_cached(monkeypatch, client):
    calls = []
    monkeypatch.setattr(db, "ping", lambda: calls.append(1))
    client.get("/health/db")
    client.get("/health/db")
    assert len(calls) == 1


def test_cache_expires(monkeypatch, client):
    calls = []
    monkeypatch.setattr(health, "CACHE_SECONDS", 0)
    monkeypatch.setattr(db, "ping", lambda: calls.append(1))
    client.get("/health/db")
    client.get("/health/db")
    assert len(calls) == 2


def test_health_rejects_post(client):
    assert client.post("/health").status_code == 405
