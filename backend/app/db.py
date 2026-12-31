import logging
import os

import psycopg

log = logging.getLogger("twin.db")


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
    ttft_ms: int | None = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            insert into messages (
                id, session_id, question, reply, outcome, provider, model,
                prompt_tokens, completion_tokens, total_ms, fallback_used, error_type, mode, ttft_ms
            ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                message_id, session_id, question, reply, outcome, provider, model,
                prompt_tokens, completion_tokens, total_ms, fallback_used, error_type, mode, ttft_ms,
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


def create_admin_login_code(challenge_id: str, code_hash: str, minutes: int, email: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_login_codes where expires_at < now()")
        conn.execute(
            """
            insert into admin_login_codes (id, code_hash, expires_at, email)
            values (%s, %s, now() + make_interval(mins => %s), %s)
            """,
            (challenge_id, code_hash, minutes, email),
        )


def count_admin_login_attempt(challenge_id: str) -> tuple[str, int, str] | None:
    """Add one try to a live code. Returns (code_hash, tries so far, email), or None if it is missing or expired."""
    with _connect() as conn:
        row = conn.execute(
            """
            update admin_login_codes set attempts = attempts + 1
            where id = %s and expires_at > now()
            returning code_hash, attempts, email
            """,
            (challenge_id,),
        ).fetchone()
    return (row[0], row[1], row[2]) if row else None


def delete_admin_login_code(challenge_id: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_login_codes where id = %s", (challenge_id,))


def create_admin_session(session_id: str, seconds: int, email: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_sessions where expires_at < now()")
        conn.execute(
            "insert into admin_sessions (id, expires_at, email) values (%s, now() + make_interval(secs => %s), %s)",
            (session_id, seconds, email),
        )


def admin_session_email(session_id: str) -> str | None:
    """The email a live session belongs to, or None if it is missing, expired or logged out."""
    with _connect() as conn:
        row = conn.execute(
            "select email from admin_sessions where id = %s and expires_at > now()", (session_id,)
        ).fetchone()
    return row[0] if row else None


def delete_admin_session(session_id: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_sessions where id = %s", (session_id,))


def delete_admin_sessions_for(email: str) -> None:
    with _connect() as conn:
        conn.execute("delete from admin_sessions where email = %s", (email,))


def active_admin_password_hash(email: str) -> str | None:
    """The stored password hash of an admin who may log in now, or None."""
    with _connect() as conn:
        row = conn.execute(
            """
            select password_hash from admin_users
            where email = %s and password_hash is not null and revoked_at is null and deleted_at is null
            """,
            (email,),
        ).fetchone()
    return row[0] if row else None


def admin_may_log_in(email: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            """
            select 1 from admin_users
            where email = %s and password_hash is not null and revoked_at is null and deleted_at is null
            """,
            (email,),
        ).fetchone()
    return row is not None


def list_admin_users() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            select email, password_hash is not null, invited_at, password_set_at,
                   first_login_at, last_login_at, revoked_at
            from admin_users where deleted_at is null
            order by invited_at desc
            """
        ).fetchall()
    return [
        {
            "email": r[0], "has_password": r[1], "invited_at": r[2].isoformat(),
            "password_set_at": r[3].isoformat() if r[3] else None,
            "first_login_at": r[4].isoformat() if r[4] else None,
            "last_login_at": r[5].isoformat() if r[5] else None,
            "revoked": r[6] is not None,
        }
        for r in rows
    ]


def invite_admin_user(email: str, password_hash: str) -> bool:
    """Add an admin with a temporary password, or invite a deleted one again. Returns False if the email is already listed and not deleted."""
    with _connect() as conn:
        row = conn.execute(
            """
            insert into admin_users (email, password_hash, invited_at)
            values (%s, %s, now())
            on conflict (email) do update set
                password_hash = excluded.password_hash, password_set_at = null,
                invited_at = now(), revoked_at = null, deleted_at = null
            where admin_users.deleted_at is not null
            returning email
            """,
            (email, password_hash),
        ).fetchone()
    return row is not None


def save_admin_password(email: str, password_hash: str) -> None:
    """Save an admin's password and when it was last changed. The owner gets a row here the first time they change it."""
    with _connect() as conn:
        conn.execute(
            """
            insert into admin_users (email, password_hash, password_set_at) values (%s, %s, now())
            on conflict (email) do update set password_hash = excluded.password_hash, password_set_at = now()
            """,
            (email, password_hash),
        )


def record_admin_login(email: str) -> None:
    with _connect() as conn:
        conn.execute(
            """
            update admin_users set first_login_at = coalesce(first_login_at, now()), last_login_at = now()
            where email = %s
            """,
            (email,),
        )


def set_admin_revoked(email: str, revoked: bool) -> bool:
    with _connect() as conn:
        with conn.transaction():
            row = conn.execute(
                """
                update admin_users set revoked_at = case when %s then now() else null end
                where email = %s and deleted_at is null returning email
                """,
                (revoked, email),
            ).fetchone()
            if row is not None and revoked:
                conn.execute("delete from admin_sessions where email = %s", (email,))
    return row is not None


def soft_delete_admin_user(email: str) -> bool:
    """Keeps the row, so the history of invites and sign-ins stays. The admin can no longer log in."""
    with _connect() as conn:
        with conn.transaction():
            row = conn.execute(
                "update admin_users set deleted_at = now() where email = %s and deleted_at is null returning email",
                (email,),
            ).fetchone()
            if row is not None:
                conn.execute("delete from admin_sessions where email = %s", (email,))
    return row is not None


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
                   round(avg(total_ms)),
                   round(avg(total_ms) filter (where outcome = 'answered')),
                   round((percentile_cont(0.5) within group (order by total_ms))
                         filter (where outcome = 'answered')),
                   round(avg(ttft_ms) filter (where outcome = 'answered'))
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
        "answered_avg_ms": int(counts[7]) if counts[7] is not None else None,
        "answered_median_ms": int(counts[8]) if counts[8] is not None else None,
        "answered_first_byte_ms": int(counts[9]) if counts[9] is not None else None,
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


VISIT_HOURLY_CAP = 200


def record_visit(country: str, device: str, source: str, mine: bool = False) -> bool:
    """Stores one visit. False when the hourly cap is reached and nothing was stored."""
    with _connect() as conn:
        recent = conn.execute(
            "select count(*) from twin_page_visits where created_at > now() - interval '1 hour'"
        ).fetchone()[0]
        if recent >= VISIT_HOURLY_CAP:
            return False
        conn.execute(
            "insert into twin_page_visits (country, device, source, mine) values (%s, %s, %s, %s)",
            (country, device, source, mine),
        )
        return True


def record_visit_time(
    visit_id: str, seconds: int, modes: list[str], country: str, device: str, source: str, mine: bool = False
) -> None:
    with _connect() as conn:
        # A tab's time only goes up, and its modes are replaced with the latest list.
        updated = conn.execute(
            """
            update twin_visit_times
            set seconds = greatest(seconds, %s), modes = %s
            where id = %s and created_at > now() - interval '1 day'
            returning id
            """,
            (seconds, modes, visit_id),
        ).fetchone()
        if updated:
            return
        recent = conn.execute(
            "select count(*) from twin_visit_times where created_at > now() - interval '1 hour'"
        ).fetchone()[0]
        if recent >= VISIT_HOURLY_CAP:
            return
        conn.execute(
            """
            insert into twin_visit_times (id, seconds, modes, country, device, source, mine)
            values (%s, %s, %s, %s, %s, %s, %s)
            on conflict (id) do nothing
            """,
            (visit_id, seconds, modes, country, device, source, mine),
        )


def claim_digest_day(day) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "insert into twin_visit_digests (day) values (%s) on conflict do nothing returning day",
            (day,),
        ).fetchone()
    return row is not None


def digest_for(day) -> dict:
    with _connect() as conn:
        visits = conn.execute(
            "select count(*) from twin_page_visits where (created_at at time zone 'UTC')::date = %s and not mine",
            (day,),
        ).fetchone()[0]
        timed, average = conn.execute(
            """
            select count(*), coalesce(avg(seconds), 0)
            from twin_visit_times where (created_at at time zone 'UTC')::date = %s and seconds > 0 and not mine
            """,
            (day,),
        ).fetchone()

        def top(sql: str) -> list[tuple[str, int]]:
            return [(name, count) for name, count in conn.execute(sql, (day,)).fetchall()]

        devices = top(
            "select device, count(*) from twin_page_visits where (created_at at time zone 'UTC')::date = %s and not mine "
            "group by device order by count(*) desc limit 5"
        )
        countries = top(
            "select country, count(*) from twin_page_visits where (created_at at time zone 'UTC')::date = %s and not mine "
            "group by country order by count(*) desc limit 5"
        )
        sources = top(
            "select source, count(*) from twin_page_visits where (created_at at time zone 'UTC')::date = %s and not mine "
            "group by source order by count(*) desc limit 5"
        )
        modes = top(
            "select mode, count(*) from twin_visit_times, unnest(modes) as mode "
            "where (created_at at time zone 'UTC')::date = %s and not mine group by mode order by count(*) desc limit 5"
        )
    return {
        "visits": visits, "timed": timed, "average_seconds": float(average),
        "devices": devices, "countries": countries, "sources": sources, "modes": modes,
    }


def visit_summary(mine: bool) -> dict:
    """Totals for the owner's numbers page: all visits from one group, either visitors or my own visits."""
    with _connect() as conn:
        total = conn.execute("select count(*) from twin_page_visits where mine = %s", (mine,)).fetchone()[0]
        today = conn.execute(
            "select count(*) from twin_page_visits where mine = %s "
            "and (created_at at time zone 'UTC')::date = (now() at time zone 'UTC')::date",
            (mine,),
        ).fetchone()[0]
        week = conn.execute(
            "select count(*) from twin_page_visits where mine = %s and created_at > now() - interval '7 days'",
            (mine,),
        ).fetchone()[0]
        timed, average = conn.execute(
            "select count(*), coalesce(avg(seconds), 0) from twin_visit_times where mine = %s and seconds > 0",
            (mine,),
        ).fetchone()

        def top(sql: str) -> list[dict]:
            return [{"name": name or "Unknown", "count": count} for name, count in conn.execute(sql, (mine,)).fetchall()]

        return {
            "total": total,
            "today": today,
            "last_7_days": week,
            "timed": timed,
            "average_seconds": round(float(average)),
            "devices": top("select device, count(*) from twin_page_visits where mine = %s group by device order by count(*) desc limit 10"),
            "countries": top("select country, count(*) from twin_page_visits where mine = %s group by country order by count(*) desc limit 10"),
            "sources": top("select source, count(*) from twin_page_visits where mine = %s group by source order by count(*) desc limit 10"),
            "modes": top(
                "select mode, count(*) from twin_visit_times, unnest(modes) as mode "
                "where mine = %s group by mode order by count(*) desc limit 10"
            ),
        }


def ping() -> None:
    """Run one trivial query. Used by the health check; reads no tables."""
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5) as conn:
        conn.execute("select 1")
