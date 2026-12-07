import logging
import os

import psycopg

log = logging.getLogger("thatme.db")


def _connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)


def create_session(session_id: str, invite_code: str | None) -> None:
    with _connect() as conn:
        conn.execute(
            """
            insert into sessions (id, invite_code)
            values (%s, (select code from invite_links where code = %s))
            """,
            (session_id, invite_code),
        )


def link_visitor(session_id: str, visitor: dict) -> None:
    with _connect() as conn:
        visitor_id = conn.execute(
            """
            insert into visitors (name, email, company, role, hiring_for, linkedin_url, consent_at)
            values (%s, %s, %s, %s, %s, %s, now())
            returning id
            """,
            (
                visitor["name"], visitor.get("email"), visitor["company"], visitor["role"],
                visitor["hiring_for"], visitor.get("linkedin_url"),
            ),
        ).fetchone()[0]
        linked = conn.execute(
            "update sessions set visitor_id = %s where id = %s and visitor_id is null returning id",
            (visitor_id, session_id),
        ).fetchone()
        if linked is None:
            raise LookupError("session not found or already linked")


def save_message(
    *,
    message_id: str,
    session_id: str,
    question: str,
    reply: str,
    outcome: str,
    provider: str | None,
    model: str | None,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_ms: int,
    fallback_used: bool,
    error_type: str | None,
    mode: str | None = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            insert into messages (
                id, session_id, question, reply, outcome, provider, model,
                prompt_tokens, completion_tokens, total_ms, fallback_used, error_type, mode
            ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                message_id, session_id, question, reply, outcome, provider, model,
                prompt_tokens, completion_tokens, total_ms, fallback_used, error_type, mode,
            ),
        )
        if outcome == "unknown":
            conn.execute(
                "insert into unknown_questions (message_id, question) values (%s, %s)",
                (message_id, question),
            )
        conn.execute(
            "update sessions set message_count = message_count + 1 where id = %s",
            (session_id,),
        )


def mark_voice_used(session_id: str) -> None:
    with _connect() as conn:
        conn.execute("update sessions set voice_used = true where id = %s", (session_id,))


def fetch_sections() -> list[tuple[str, str, bool]]:
    """Every knowledge section, in display order: (title, body, enabled)."""
    with _connect() as conn:
        rows = conn.execute(
            "select title, body, enabled from knowledge_sections order by position, title"
        ).fetchall()
    return [(title, body, enabled) for title, body, enabled in rows]


def list_sections() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            select id, title, body, enabled, position, updated_at
            from knowledge_sections order by position, title
            """
        ).fetchall()
    return [
        {"id": str(r[0]), "title": r[1], "body": r[2], "enabled": r[3], "position": r[4], "updated_at": r[5].isoformat()}
        for r in rows
    ]


def create_section(title: str, body: str, enabled: bool) -> str:
    with _connect() as conn:
        row = conn.execute(
            """
            insert into knowledge_sections (title, body, enabled, position)
            values (%s, %s, %s, (select coalesce(max(position), 0) + 1 from knowledge_sections))
            returning id
            """,
            (title, body, enabled),
        ).fetchone()
    return str(row[0])


def update_section(section_id: str, title: str, body: str, enabled: bool) -> bool:
    """Save a new version. The previous version goes to knowledge_history first."""
    with _connect() as conn:
        with conn.transaction():
            previous = conn.execute(
                "select title, body from knowledge_sections where id = %s for update", (section_id,)
            ).fetchone()
            if previous is None:
                return False
            conn.execute(
                "insert into knowledge_history (section_id, title, body) values (%s, %s, %s)",
                (section_id, previous[0], previous[1]),
            )
            conn.execute(
                "update knowledge_sections set title = %s, body = %s, enabled = %s, updated_at = now() where id = %s",
                (title, body, enabled, section_id),
            )
    return True


def delete_section(section_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "delete from knowledge_sections where id = %s returning id", (section_id,)
        ).fetchone()
    return row is not None


def list_history(section_id: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            select id, title, body, saved_at from knowledge_history
            where section_id = %s order by saved_at desc limit 50
            """,
            (section_id,),
        ).fetchall()
    return [{"id": str(r[0]), "title": r[1], "body": r[2], "saved_at": r[3].isoformat()} for r in rows]


def restore_version(section_id: str, history_id: str) -> bool:
    with _connect() as conn:
        with conn.transaction():
            old = conn.execute(
                "select title, body from knowledge_history where id = %s and section_id = %s",
                (history_id, section_id),
            ).fetchone()
            if old is None:
                return False
            current = conn.execute(
                "select title, body, enabled from knowledge_sections where id = %s for update", (section_id,)
            ).fetchone()
            if current is None:
                return False
            conn.execute(
                "insert into knowledge_history (section_id, title, body) values (%s, %s, %s)",
                (section_id, current[0], current[1]),
            )
            conn.execute(
                "update knowledge_sections set title = %s, body = %s, updated_at = now() where id = %s",
                (old[0], old[1], section_id),
            )
    return True


def create_admin_login_code(challenge_id: str, code_hash: str, minutes: int) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_login_codes where expires_at < now()")
        conn.execute(
            """
            insert into admin_login_codes (id, code_hash, expires_at)
            values (%s, %s, now() + make_interval(mins => %s))
            """,
            (challenge_id, code_hash, minutes),
        )


def count_admin_login_attempt(challenge_id: str) -> tuple[str, int] | None:
    """Add one try to a live code. Returns (code_hash, tries so far), or None if it is missing or expired."""
    with _connect() as conn:
        row = conn.execute(
            """
            update admin_login_codes set attempts = attempts + 1
            where id = %s and expires_at > now()
            returning code_hash, attempts
            """,
            (challenge_id,),
        ).fetchone()
    return (row[0], row[1]) if row else None


def delete_admin_login_code(challenge_id: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_login_codes where id = %s", (challenge_id,))


def create_admin_session(session_id: str, seconds: int) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_sessions where expires_at < now()")
        conn.execute(
            "insert into admin_sessions (id, expires_at) values (%s, now() + make_interval(secs => %s))",
            (session_id, seconds),
        )


def admin_session_exists(session_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "select 1 from admin_sessions where id = %s and expires_at > now()", (session_id,)
        ).fetchone()
    return row is not None


def delete_admin_session(session_id: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_sessions where id = %s", (session_id,))


def count_sessions() -> int:
    with _connect() as conn:
        return conn.execute("select count(*) from sessions").fetchone()[0]


def list_visitor_sessions(limit: int, offset: int) -> list[dict]:
    """Newest visits first. Visitors who skipped the form have no name or company."""
    with _connect() as conn:
        rows = conn.execute(
            """
            select s.id, s.started_at, s.message_count, s.voice_used, s.invite_code,
                   v.name, v.email, v.company, v.role, v.hiring_for, v.linkedin_url,
                   (select m.question from messages m where m.session_id = s.id
                    order by m.created_at desc limit 1)
            from sessions s
            left join visitors v on v.id = s.visitor_id
            order by s.started_at desc
            limit %s offset %s
            """,
            (limit, offset),
        ).fetchall()
    return [
        {
            "id": str(r[0]), "started_at": r[1].isoformat(), "message_count": r[2], "voice_used": r[3],
            "invite_code": r[4], "name": r[5], "email": r[6], "company": r[7], "role": r[8],
            "hiring_for": r[9], "linkedin_url": r[10], "last_question": r[11],
        }
        for r in rows
    ]


def session_messages(session_id: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            select id, question, reply, outcome, provider, total_ms, mode, fallback_used, created_at, error_type
            from messages where session_id = %s order by created_at
            """,
            (session_id,),
        ).fetchall()
    return [
        {
            "id": str(r[0]), "question": r[1], "reply": r[2], "outcome": r[3], "provider": r[4],
            "total_ms": r[5], "mode": r[6], "fallback_used": r[7], "created_at": r[8].isoformat(),
            "error_type": r[9],
        }
        for r in rows
    ]


def outcome_totals(days: int) -> dict:
    with _connect() as conn:
        counts = conn.execute(
            """
            select count(*),
                   count(*) filter (where outcome = 'answered'),
                   count(*) filter (where outcome = 'unknown'),
                   count(*) filter (where outcome = 'refused'),
                   count(*) filter (where outcome = 'error'),
                   count(*) filter (where fallback_used),
                   round(avg(total_ms))
            from messages where created_at > now() - make_interval(days => %s)
            """,
            (days,),
        ).fetchone()
        visits = conn.execute(
            """
            select count(*), count(visitor_id) from sessions
            where started_at > now() - make_interval(days => %s)
            """,
            (days,),
        ).fetchone()
        open_unknown = conn.execute("select count(*) from unknown_questions where resolved = false").fetchone()[0]
    return {
        "questions": counts[0], "answered": counts[1], "unknown": counts[2], "refused": counts[3],
        "errors": counts[4], "fallbacks": counts[5], "avg_ms": int(counts[6]) if counts[6] is not None else None,
        "visits": visits[0], "identified_visits": visits[1], "open_unknown_questions": open_unknown,
    }


def question_metrics(days: int, limit: int) -> list[dict]:
    """The same question, asked with different spacing or capitals, counts as one question."""
    with _connect() as conn:
        rows = conn.execute(
            r"""
            select min(question), count(*),
                   count(*) filter (where outcome = 'answered'),
                   count(*) filter (where outcome = 'unknown'),
                   count(*) filter (where outcome = 'refused'),
                   count(*) filter (where outcome = 'error'),
                   round(avg(total_ms)), max(created_at)
            from messages
            where created_at > now() - make_interval(days => %s)
            group by lower(regexp_replace(trim(question), '\s+', ' ', 'g'))
            order by count(*) desc, max(created_at) desc
            limit %s
            """,
            (days, limit),
        ).fetchall()
    return [
        {
            "question": r[0], "asked": r[1], "answered": r[2], "unknown": r[3], "refused": r[4],
            "errors": r[5], "avg_ms": int(r[6]) if r[6] is not None else None, "last_asked": r[7].isoformat(),
        }
        for r in rows
    ]


def usage_daily(days: int) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            select day, provider, requests, tokens, errors, fallbacks
            from api_usage_daily where day > current_date - %s
            order by day, provider
            """,
            (days,),
        ).fetchall()
    return [
        {
            "day": r[0].isoformat(), "provider": r[1], "requests": int(r[2]), "tokens": int(r[3]),
            "errors": int(r[4]), "fallbacks": int(r[5]),
        }
        for r in rows
    ]


def safe(fn, *args, **kwargs) -> None:
    try:
        fn(*args, **kwargs)
    except Exception:
        log.exception("background write failed: %s", fn.__name__)
