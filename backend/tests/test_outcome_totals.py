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
    counts = (10, 6, 2, 1, 1, 0, 900, 1400, 1200)  # all-outcome avg, then answered avg and median
    fake_connect(monkeypatch, [counts, (4, 3), (2,)])

    totals = db.outcome_totals(30)

    assert totals["avg_ms"] == 900
    assert totals["answered_avg_ms"] == 1400
    assert totals["answered_median_ms"] == 1200
    assert totals["unknown"] == 2
    assert totals["open_unknown_questions"] == 2


def test_answered_times_are_none_when_nothing_was_answered(monkeypatch):
    counts = (3, 0, 2, 1, 0, 0, 40, None, None)
    fake_connect(monkeypatch, [counts, (0, 0), (0,)])

    totals = db.outcome_totals(30)

    assert totals["answered_avg_ms"] is None
    assert totals["answered_median_ms"] is None
