from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db, main, notify, visits
from app.ratelimit import RateLimiter

HUMAN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
TAB_ID = "11111111-2222-4333-8444-555555555555"


class FakeCursor:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row

    def fetchall(self):
        return []


class FakeConn:
    """Stands in for a database connection: returns a fixed recent count and a fixed 'updated' result."""

    def __init__(self, recent=0, updated=False):
        self.recent = recent
        self.updated = updated
        self.sql: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.sql.append(" ".join(sql.split()))
        if "returning id" in sql:
            return FakeCursor((TAB_ID,) if self.updated else None)
        if "count(*)" in sql:
            return FakeCursor((self.recent,))
        return FakeCursor(None)

    def wrote(self, table):
        return any(s.startswith(f"insert into {table}") for s in self.sql)


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    monkeypatch.setattr(main, "visit_limiter", RateLimiter(limit=1000, window_seconds=300))


@pytest.fixture
def recorded(monkeypatch):
    calls = {"visits": [], "times": []}
    monkeypatch.setattr(db, "record_visit", lambda *args: calls["visits"].append(args))
    monkeypatch.setattr(db, "record_visit_time", lambda *args: calls["times"].append(args))
    # Endpoint tests never reach the database: the daily digest is not claimed.
    monkeypatch.setattr(db, "claim_digest_day", lambda day: False)
    return calls


@pytest.fixture
def client():
    return TestClient(main.app)


# Helpers used by the endpoint.

def test_bots_and_empty_user_agents_are_skipped():
    assert visits.is_bot("")
    assert visits.is_bot("Googlebot/2.1 (+http://www.google.com/bot.html)")
    assert visits.is_bot("curl/8.4.0")
    assert visits.is_bot("Mozilla/5.0 (compatible; facebookexternalhit/1.1)")
    assert not visits.is_bot(HUMAN)


def test_device_is_coarse():
    assert visits.device_of(HUMAN) == "desktop"
    assert visits.device_of("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)") == "mobile"
    assert visits.device_of("Mozilla/5.0 (Linux; Android 14; Pixel 8)") == "mobile"
    assert visits.device_of("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)") == "tablet"


def test_country_must_be_a_two_letter_code():
    assert visits.country_of("IN") == "IN"
    assert visits.country_of("New Delhi, India") == ""
    assert visits.country_of("") == ""


def test_source_must_be_a_host_name():
    assert visits.source_of("") == ""
    assert visits.source_of("linkedin.com") == "linkedin.com"
    assert visits.source_of("https://example.com/path") is None
    assert visits.source_of("bad source") is None


def test_visit_id_must_be_a_uuid():
    assert visits.valid_visit_id(TAB_ID)
    assert not visits.valid_visit_id("not-a-uuid")
    assert not visits.valid_visit_id(None)


# The endpoint.

def test_human_visit_is_recorded_with_country_device_and_source(client, recorded):
    r = client.post(
        "/visit",
        json={"kind": "visit", "source": "linkedin.com"},
        headers={"user-agent": HUMAN, "x-vercel-ip-country": "IN"},
    )
    assert r.status_code == 204
    assert recorded["visits"] == [("IN", "desktop", "linkedin.com")]


def test_bot_visit_is_not_recorded(client, recorded):
    r = client.post("/visit", json={"kind": "visit"}, headers={"user-agent": "Googlebot/2.1"})
    assert r.status_code == 204
    assert recorded["visits"] == []


def test_time_report_is_recorded_with_modes(client, recorded):
    r = client.post(
        "/visit",
        json={"kind": "time", "visit_id": TAB_ID, "seconds": 95, "modes": ["text", "voice"], "source": ""},
        headers={"user-agent": HUMAN, "x-vercel-ip-country": "US"},
    )
    assert r.status_code == 204
    assert recorded["times"] == [(TAB_ID, 95, ["text", "voice"], "US", "desktop", "")]


def test_time_report_needs_a_valid_visit_id(client, recorded):
    r = client.post("/visit", json={"kind": "time", "visit_id": "bad", "seconds": 5}, headers={"user-agent": HUMAN})
    assert r.status_code == 400
    assert recorded["times"] == []


def test_invalid_source_is_rejected(client, recorded):
    r = client.post("/visit", json={"kind": "visit", "source": "https://evil.example/x"}, headers={"user-agent": HUMAN})
    assert r.status_code == 400
    assert recorded["visits"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "visit", "modes": ["text", "voice", "avatar", "text"]},  # more than three modes
        {"kind": "visit", "modes": ["shopping"]},  # unknown mode
        {"kind": "time", "visit_id": TAB_ID, "seconds": 14401},  # longer than the cap
        {"kind": "visit", "email": "someone@example.com"},  # fields that must never be sent
        {"kind": "other"},
    ],
)
def test_bad_bodies_are_rejected(client, recorded, body):
    r = client.post("/visit", json=body, headers={"user-agent": HUMAN})
    assert r.status_code == 422
    assert recorded == {"visits": [], "times": []}


def test_visits_are_rate_limited(client, recorded, monkeypatch):
    monkeypatch.setattr(main, "visit_limiter", RateLimiter(limit=1, window_seconds=300))
    first = client.post("/visit", json={"kind": "visit"}, headers={"user-agent": HUMAN})
    second = client.post("/visit", json={"kind": "visit"}, headers={"user-agent": HUMAN})
    assert first.status_code == 204
    assert second.status_code == 429


def test_daily_digest_is_sent_on_the_first_visit_of_a_day(client, recorded, monkeypatch):
    sent = []
    monkeypatch.setattr(db, "claim_digest_day", lambda day: True)
    monkeypatch.setattr(db, "digest_for", lambda day: {
        "visits": 3, "timed": 2, "average_seconds": 130.0,
        "devices": [("desktop", 2), ("mobile", 1)], "countries": [("IN", 3)],
        "sources": [("", 2), ("linkedin.com", 1)], "modes": [("text", 3), ("voice", 1)],
    })
    monkeypatch.setattr(notify, "send_visit_digest", sent.append)
    client.post("/visit", json={"kind": "visit"}, headers={"user-agent": HUMAN})
    assert len(sent) == 1
    assert "AI Twin visits" in sent[0]
    assert "Visitors: 3" in sent[0]
    assert "Average time on screen: 2m 10s" in sent[0]
    assert "Sources: Unknown 2, linkedin.com 1" in sent[0]


# Digest and database behaviour.

def test_digest_is_not_sent_for_a_day_with_no_visits(monkeypatch):
    sent = []
    monkeypatch.setattr(db, "claim_digest_day", lambda day: True)
    monkeypatch.setattr(db, "digest_for", lambda day: {
        "visits": 0, "timed": 0, "average_seconds": 0.0, "devices": [], "countries": [], "sources": [], "modes": [],
    })
    monkeypatch.setattr(notify, "send_visit_digest", sent.append)
    visits.send_yesterday_digest()
    assert sent == []


def test_digest_text_says_no_data_when_no_time_was_reported():
    text = visits.digest_text(date(2026, 12, 26), {
        "visits": 1, "timed": 0, "average_seconds": 0.0, "devices": [("desktop", 1)],
        "countries": [], "sources": [], "modes": [],
    })
    assert "Average time on screen: no data" in text
    assert "Countries: none" in text


def test_visit_is_not_stored_once_the_hourly_cap_is_reached(monkeypatch):
    conn = FakeConn(recent=db.VISIT_HOURLY_CAP)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit("IN", "desktop", "")
    assert not conn.wrote("twin_page_visits")


def test_visit_is_stored_under_the_cap(monkeypatch):
    conn = FakeConn(recent=5)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit("IN", "desktop", "linkedin.com")
    assert conn.wrote("twin_page_visits")


def test_time_only_goes_up_for_an_existing_tab(monkeypatch):
    conn = FakeConn(updated=True)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit_time(TAB_ID, 30, ["text"], "IN", "desktop", "")
    assert any("greatest(seconds" in s for s in conn.sql)
    assert not conn.wrote("twin_visit_times")


def test_new_tab_time_is_stored_under_the_cap(monkeypatch):
    conn = FakeConn(updated=False, recent=0)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit_time(TAB_ID, 30, ["text"], "IN", "desktop", "")
    assert conn.wrote("twin_visit_times")


def test_digest_is_claimed_once_per_day(monkeypatch):
    class ClaimConn(FakeConn):
        def execute(self, sql, params=()):
            self.sql.append(" ".join(sql.split()))
            return FakeCursor((date(2026, 12, 26),) if self.first else None)

    first = ClaimConn()
    first.first = True
    monkeypatch.setattr(db, "_connect", lambda: first)
    assert db.claim_digest_day(date(2026, 12, 26)) is True
    second = ClaimConn()
    second.first = False
    monkeypatch.setattr(db, "_connect", lambda: second)
    assert db.claim_digest_day(date(2026, 12, 26)) is False
