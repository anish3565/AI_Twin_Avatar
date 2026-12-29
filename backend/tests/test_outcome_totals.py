from contextlib import contextmanager

from app import db


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConn:
    """Returns fixed rows for each of the three queries in outcome_totals, in order."""

    def __init__(self, rows):
        self.rows = list(rows)

    def execute(self, sql, params=None):
        return FakeResult(self.rows.pop(0))


def fake_connect(monkeypatch, rows):
    @contextmanager
    def connect():
        yield FakeConn(rows)

    monkeypatch.setattr(db, "_connect", connect)


def test_outcome_totals_reports_answered_average_and_median(monkeypatch):
    counts = (10, 6, 2, 1, 1, 0, 900, 1400, 1200, 280)  # all-outcome avg, answered avg, answered median, answered first byte
    fake_connect(monkeypatch, [counts, (4, 3), (2,)])

    totals = db.outcome_totals(30)

    assert totals["avg_ms"] == 900
    assert totals["answered_avg_ms"] == 1400
    assert totals["answered_median_ms"] == 1200
    assert totals["answered_first_byte_ms"] == 280
    assert totals["unknown"] == 2
    assert totals["open_unknown_questions"] == 2


def test_answered_times_are_none_when_nothing_was_answered(monkeypatch):
    counts = (3, 0, 2, 1, 0, 0, 40, None, None, None)
    fake_connect(monkeypatch, [counts, (0, 0), (0,)])

    totals = db.outcome_totals(30)

    assert totals["answered_avg_ms"] is None
    assert totals["answered_median_ms"] is None
    assert totals["answered_first_byte_ms"] is None


def test_first_byte_is_noted_once_and_chunks_pass_through():
    import asyncio
    import time

    from app import main

    async def source():
        for chunk in ("a", "b"):
            await asyncio.sleep(0.01)
            yield chunk

    async def collect():
        state = {"started": time.perf_counter()}
        out = [chunk async for chunk in main._record_first_byte(source(), state)]
        return out, state

    out, state = asyncio.run(collect())

    assert out == ["a", "b"]
    assert 0 < state["ttft_ms"] < 1000


def test_saved_stream_passes_first_byte_time_to_the_database(monkeypatch):
    from app import main

    seen = {}
    monkeypatch.setattr(db, "safe", lambda fn, **kwargs: seen.update(kwargs))
    monkeypatch.setattr(db, "mark_voice_used", lambda session_id: None)
    state = {
        "message_id": "m", "session_id": "s", "question": "q", "reply": "r", "outcome": "answered",
        "mode": "text", "voice": False, "ttft_ms": 275, "total_ms": 900,
    }

    main._save_streamed(state)

    assert seen["ttft_ms"] == 275
