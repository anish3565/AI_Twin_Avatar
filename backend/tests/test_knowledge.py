import asyncio

import pytest

from app import db, knowledge_store
from app.guard import reply_is_safe
from app.prompt import format_sections


@pytest.fixture(autouse=True)
def fresh_cache():
    knowledge_store.clear_cache()
    yield
    knowledge_store.clear_cache()


def test_format_sections_uses_title_headings_and_skips_empty_bodies():
    text = format_sections([("Resume", "Built pipelines.\n"), ("Empty", "   "), ("FAQ", "Answers here.")])
    assert text == "## Resume\nBuilt pipelines.\n\n## FAQ\nAnswers here."


def test_only_enabled_sections_reach_the_bot(monkeypatch):
    rows = [("Resume", "Skills: Python.", True), ("Old note", "Stale fact.", False)]
    monkeypatch.setattr(db, "fetch_sections", lambda: rows)
    text = asyncio.run(knowledge_store.current_knowledge())
    assert "Skills: Python." in text
    assert "Stale fact." not in text


def test_falls_back_to_files_when_database_fails(monkeypatch):
    def boom():
        raise RuntimeError("database down")
    monkeypatch.setattr(db, "fetch_sections", boom)
    text = asyncio.run(knowledge_store.current_knowledge())
    assert "## resume" in text


def test_falls_back_to_files_when_table_is_empty(monkeypatch):
    monkeypatch.setattr(db, "fetch_sections", lambda: [])
    text = asyncio.run(knowledge_store.current_knowledge())
    assert "## resume" in text


def test_all_sections_disabled_gives_no_knowledge(monkeypatch):
    monkeypatch.setattr(db, "fetch_sections", lambda: [("Resume", "Hidden.", False)])
    assert asyncio.run(knowledge_store.current_knowledge()) == ""


def test_database_read_is_cached_then_refreshed_after_clear(monkeypatch):
    calls = []

    def fetch():
        calls.append(1)
        return [("Resume", f"Version {len(calls)}.", True)]

    monkeypatch.setattr(db, "fetch_sections", fetch)
    assert "Version 1." in asyncio.run(knowledge_store.current_knowledge())
    assert "Version 1." in asyncio.run(knowledge_store.current_knowledge())
    assert len(calls) == 1
    knowledge_store.clear_cache()
    assert "Version 2." in asyncio.run(knowledge_store.current_knowledge())


def test_link_from_database_knowledge_is_allowed():
    knowledge = "## Projects\nCode: https://github.com/example/new-project"
    assert reply_is_safe("See https://github.com/example/new-project", knowledge)
    assert not reply_is_safe("See https://github.com/example/other", knowledge)
