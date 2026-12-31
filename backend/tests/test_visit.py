import logging
from datetime import UTC, date, datetime

import httpx
import pytest
from app import db, main, notify, visits
from app.ratelimit import RateLimiter
from fastapi.testclient import TestClient

SITE = "https://twin.example"
HUMAN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
PHONE = "Mozilla/5.0 (Linux; Android 14; CUBOT P30) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
IN_APP = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 300.0.0.0"
FB_APP = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 [FBAN/FBIOS;FBAV/440.0]"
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
        self.params: list[tuple] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.sql.append(" ".join(sql.split()))
        self.params.append(tuple(params))
        if "returning id" in sql:
            return FakeCursor((TAB_ID,) if self.updated else None)
        if "count(*)" in sql:
            return FakeCursor((self.recent,))
        return FakeCursor(None)

    def wrote(self, table):
        return any(s.startswith(f"insert into {table}") for s in self.sql)


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", SITE)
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
    return TestClient(main.app, headers={"origin": SITE})


# Bots and devices.

@pytest.mark.parametrize(
    "agent",
    [
        "",
        "Googlebot/2.1 (+http://www.google.com/bot.html)",
        "curl/8.4.0",
        "Wget/1.21",
        "python-requests/2.31",
        "Python-urllib/3.11",
        "Mozilla/5.0 (compatible; facebookexternalhit/1.1)",
        "Mozilla/5.0 HeadlessChrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0) Chrome/120 Lighthouse",
        "Mozilla/5.0 (compatible; Bingbot/2.0)",
    ],
)
def test_bots_and_scripts_are_dropped(agent):
    assert visits.is_bot(agent)


@pytest.mark.parametrize("agent", [HUMAN, PHONE, IN_APP, FB_APP])
def test_real_phones_and_in_app_browsers_are_counted(agent):
    assert not visits.is_bot(agent)


def test_cubot_phone_is_not_a_bot_name_match():
    assert "bot" in PHONE.lower()  # the name contains "bot" but it is a phone
    assert not visits.is_bot(PHONE)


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


def test_origin_must_be_the_site(monkeypatch):
    assert visits.from_our_site(SITE)
    assert visits.from_our_site(SITE + "/")
    assert not visits.from_our_site("https://elsewhere.example")
    assert not visits.from_our_site("")
    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    assert not visits.from_our_site(SITE)


# The endpoint.

def test_human_visit_is_recorded_with_country_device_and_source(client, recorded):
    r = client.post(
        "/visit",
        json={"kind": "visit", "source": "linkedin.com"},
        headers={"user-agent": HUMAN, "x-vercel-ip-country": "IN"},
    )
    assert r.status_code == 204
    assert recorded["visits"] == [("IN", "desktop", "linkedin.com", False)]


def test_dropped_and_counted_requests_get_the_same_answer(client, recorded):
    counted = client.post("/visit", json={"kind": "visit"}, headers={"user-agent": HUMAN})
    bot = client.post("/visit", json={"kind": "visit"}, headers={"user-agent": "Googlebot/2.1"})
    wrong_site = TestClient(main.app).post(
        "/visit", json={"kind": "visit"}, headers={"user-agent": HUMAN, "origin": "https://elsewhere.example"}
    )
    assert (counted.status_code, bot.status_code, wrong_site.status_code) == (204, 204, 204)
    assert counted.content == bot.content == wrong_site.content == b""
    assert recorded["visits"] == [("", "desktop", "", False)]  # only the real one counted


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
    assert recorded["times"] == [(TAB_ID, 95, ["text", "voice"], "US", "desktop", "", False)]


def test_time_report_needs_a_valid_visit_id(client, recorded):
    r = client.post("/visit", json={"kind": "time", "visit_id": "bad", "seconds": 5}, headers={"user-agent": HUMAN})
    assert r.status_code == 400
    assert recorded["times"] == []


def test_my_own_visits_are_stored_apart(client, recorded, monkeypatch):
    sent = []
    monkeypatch.setattr(db, "claim_digest_day", lambda day: True)
    monkeypatch.setattr(notify, "send_visit_digest", sent.append)
    client.post("/visit", json={"kind": "visit", "mine": True}, headers={"user-agent": HUMAN})
    client.post(
        "/visit",
        json={"kind": "time", "visit_id": TAB_ID, "seconds": 40, "modes": ["avatar"], "mine": True},
        headers={"user-agent": HUMAN},
    )
    assert recorded["visits"] == [("", "desktop", "", True)]
    assert recorded["times"][0][-1] is True
    assert sent == []  # my visit does not trigger the digest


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


def test_visit_is_stored_under_the_cap_with_the_mine_flag(monkeypatch):
    conn = FakeConn(recent=5)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit("IN", "desktop", "linkedin.com", True)
    assert conn.wrote("twin_page_visits")
    assert conn.params[-1] == ("IN", "desktop", "linkedin.com", True)


def test_time_only_goes_up_for_an_existing_tab(monkeypatch):
    conn = FakeConn(updated=True)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit_time(TAB_ID, 30, ["text"], "IN", "desktop", "")
    assert any("greatest(seconds" in s for s in conn.sql)
    assert not conn.wrote("twin_visit_times")


def test_new_tab_time_is_stored_under_the_cap(monkeypatch):
    conn = FakeConn(updated=False, recent=0)
    monkeypatch.setattr(db, "_connect", lambda: conn)
    db.record_visit_time(TAB_ID, 30, ["text"], "IN", "desktop", "", False)
    assert conn.wrote("twin_visit_times")


def test_digest_is_claimed_once_per_day(monkeypatch):
    class ClaimConn(FakeConn):
        def __init__(self, first):
            super().__init__()
            self.first = first

        def execute(self, sql, params=()):
            self.sql.append(" ".join(sql.split()))
            return FakeCursor((date(2026, 12, 26),) if self.first else None)

    monkeypatch.setattr(db, "_connect", lambda: ClaimConn(first=True))
    assert db.claim_digest_day(date(2026, 12, 26)) is True
    monkeypatch.setattr(db, "_connect", lambda: ClaimConn(first=False))
    assert db.claim_digest_day(date(2026, 12, 26)) is False


def test_owner_numbers_are_split_by_the_mine_flag(monkeypatch):
    conn = FakeConn()

    def execute(sql, params=()):
        conn.sql.append(" ".join(sql.split()))
        conn.params.append(tuple(params))
        if "avg(seconds)" in sql:
            return FakeCursor((2, 130.4))
        if "interval '7 days'" in sql:
            return FakeCursor((4,))
        if "(now() at time zone 'UTC')::date" in sql:
            return FakeCursor((1,))
        return FakeCursor((7,))

    conn.execute = execute
    monkeypatch.setattr(db, "_connect", lambda: conn)
    result = db.visit_summary(True)
    assert (result["total"], result["today"], result["last_7_days"]) == (7, 1, 4)
    assert result["timed"] == 2 and result["average_seconds"] == 130
    assert all(p == (True,) for p in conn.params), "every query is filtered to one group"


# Instant visit message.

@pytest.fixture
def alerts(monkeypatch, recorded):
    sent = []
    monkeypatch.setattr(db, "record_visit", lambda *args: True)
    monkeypatch.setattr(notify, "send_visit_alert", sent.append)
    return sent


def test_each_counted_visit_sends_a_message_at_once(client, alerts):
    client.post("/visit", json={"kind": "visit", "source": "linkedin.com"},
                headers={"user-agent": PHONE, "x-vercel-ip-country": "IN"})
    assert len(alerts) == 1
    assert alerts[0].startswith(
        "🤖 <b>AI Twin opened</b>\n\n📱 Mobile\n🔗 linkedin.com\n🇮🇳 India\n\n🕒 ")


def test_my_own_visits_bots_and_time_reports_send_no_message(client, alerts):
    client.post("/visit", json={"kind": "visit", "mine": True}, headers={"user-agent": HUMAN})
    client.post("/visit", json={"kind": "visit"}, headers={"user-agent": "curl/8.0"})
    client.post("/visit", json={"kind": "time", "visit_id": TAB_ID, "seconds": 40}, headers={"user-agent": HUMAN})
    assert alerts == []


def test_a_visit_that_was_not_stored_sends_no_message(client, alerts, monkeypatch):
    monkeypatch.setattr(db, "record_visit", lambda *args: False)  # the hourly cap was reached
    client.post("/visit", json={"kind": "visit"}, headers={"user-agent": HUMAN})
    assert alerts == []


def test_visit_text_is_in_india_time_and_names_gaps():
    text = visits.visit_text("", "desktop", "", datetime(2026, 12, 31, 20, 0, tzinfo=UTC))
    assert "🔗 Direct link" in text
    assert "Unknown country" in text
    assert "1 Jan 2027 · 01:30 IST" in text
    assert visits.country_label("BR") == "🇧🇷 BR"  # no name listed, so the code


def test_record_visit_says_whether_it_stored_the_visit(monkeypatch):
    monkeypatch.setattr(db, "_connect", lambda: FakeConn(recent=0))
    assert db.record_visit("IN", "desktop", "") is True
    monkeypatch.setattr(db, "_connect", lambda: FakeConn(recent=db.VISIT_HOURLY_CAP))
    assert db.record_visit("IN", "desktop", "") is False


def test_visit_alert_uses_the_visit_bot_only(monkeypatch):
    posts = []
    monkeypatch.setenv("VISIT_ALERT_BOT_TOKEN", "visit-token")
    monkeypatch.setenv("VISIT_ALERT_CHAT_ID", "7")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "lead-token")
    monkeypatch.setattr(notify.httpx, "post", lambda url, **kw: posts.append((url, kw["json"])) or _Ok())
    notify.send_visit_alert("hello")
    assert posts == [("https://api.telegram.org/botvisit-token/sendMessage", {"chat_id": "7", "text": "hello", "parse_mode": "HTML"})]


class _Ok:
    def raise_for_status(self):
        pass


def test_lead_message_has_bold_labels_and_escapes_what_the_visitor_typed():
    text = notify.format_lead({"name": "A <b>&", "company": "Comp", "hiring_for": "Soft", "email": ""})
    assert text == (
        "👤 <b>New visitor identified</b>\n\n<b>Name:</b> A &lt;b&gt;&amp;\n"
        "<b>Company:</b> Comp\n<b>Hiring for:</b> Soft"
    )


@pytest.mark.parametrize("status", [200, 401])
def test_bot_tokens_never_reach_the_logs(monkeypatch, caplog, status):
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status)))
    monkeypatch.setattr(notify.httpx, "post", client.post)
    for name in ("TELEGRAM_BOT_TOKEN", "VISIT_ALERT_BOT_TOKEN"):
        monkeypatch.setenv(name, "123:SECRET")
    for name in ("TELEGRAM_CHAT_ID", "VISIT_ALERT_CHAT_ID"):
        monkeypatch.setenv(name, "7")
    caplog.set_level(logging.DEBUG)
    notify.send_lead_alert({"name": "A"})
    notify.send_visit_alert("hello")
    notify.send_visit_digest("hello")
    assert "SECRET" not in caplog.text
    assert caplog.text.count("Telegram") == (3 if status == 401 else 0)  # failures are still reported
