create extension if not exists pgcrypto;

create table if not exists invite_links (
    code          text primary key,
    company       text not null,
    job_title     text,
    date_applied  date,
    notes         text,
    created_at    timestamptz not null default now()
);

create table if not exists visitors (
    id            uuid primary key default gen_random_uuid(),
    name          text,
    email         text,
    company       text,
    role          text,
    hiring_for    text,
    linkedin_url  text,
    consent_at    timestamptz not null,
    created_at    timestamptz not null default now()
);

create table if not exists sessions (
    id            uuid primary key default gen_random_uuid(),
    visitor_id    uuid references visitors(id) on delete set null,
    invite_code   text references invite_links(code) on delete set null,
    started_at    timestamptz not null default now(),
    ended_at      timestamptz,
    device        text,
    country       text,
    referrer      text,
    voice_used    boolean not null default false,
    summary       text,
    tags          text[] not null default '{}',
    message_count integer not null default 0 check (message_count >= 0)
);

create table if not exists messages (
    id                uuid primary key default gen_random_uuid(),
    session_id        uuid not null references sessions(id) on delete cascade,
    question          text not null,
    reply             text,
    provider          text,
    model             text,
    prompt_tokens     integer,
    completion_tokens integer,
    ttft_ms           integer,
    total_ms          integer,
    outcome           text not null check (outcome in ('answered', 'unknown', 'refused', 'error')),
    error_type        text,
    mode              text check (mode in ('avatar', 'voice', 'text')),
    fallback_used     boolean not null default false,
    rating            smallint check (rating in (-1, 1)),
    created_at        timestamptz not null default now()
);

create table if not exists unknown_questions (
    id            uuid primary key default gen_random_uuid(),
    message_id    uuid references messages(id) on delete cascade,
    question      text not null,
    resolved      boolean not null default false,
    created_at    timestamptz not null default now()
);

create table if not exists events (
    id            uuid primary key default gen_random_uuid(),
    session_id    uuid references sessions(id) on delete cascade,
    name          text not null,
    component     text,
    duration_ms   integer,
    success       boolean,
    detail        jsonb,
    created_at    timestamptz not null default now()
);

create index if not exists sessions_invite_code_idx on sessions (invite_code);
create index if not exists sessions_visitor_id_idx on sessions (visitor_id);
create index if not exists messages_session_id_idx on messages (session_id, created_at);
create index if not exists messages_created_at_idx on messages (created_at);
create index if not exists unknown_questions_unresolved_idx on unknown_questions (resolved) where resolved = false;
create index if not exists events_session_id_idx on events (session_id);
create index if not exists events_created_at_idx on events (created_at);

alter table invite_links enable row level security;
alter table visitors enable row level security;
alter table sessions enable row level security;
alter table messages enable row level security;
alter table unknown_questions enable row level security;
alter table events enable row level security;

-- No public policies. The backend connects with its own database credentials, which bypass row-level security.
-- Anonymous or signed-in database users get no access.

-- Admin page: login codes, sessions, and invited admins (see migrations 003, 005, 006).

-- One-time codes for admin login. Only a keyed hash of each code is stored, never the code.
create table if not exists admin_login_codes (
    id          text primary key,
    code_hash   text not null,
    expires_at  timestamptz not null,
    attempts    integer not null default 0,
    created_at  timestamptz not null default now()
);

create index if not exists admin_login_codes_expires_idx on admin_login_codes (expires_at);

-- Only the backend (direct database connection) reads or writes this table.
alter table admin_login_codes enable row level security;

-- Admin login sessions. The cookie holds an id that must be listed here, so logging out revokes it.
create table if not exists admin_sessions (
    id          text primary key,
    expires_at  timestamptz not null,
    created_at  timestamptz not null default now()
);

create index if not exists admin_sessions_expires_idx on admin_sessions (expires_at);

-- Only the backend (direct database connection) reads or writes this table.
alter table admin_sessions enable row level security;

-- Admins the owner has invited. The owner's own login stays in the environment settings (ADMIN_EMAIL, ADMIN_PASSWORD).
-- Passwords are stored only as salted hashes. Invite codes are stored only as keyed hashes.
create table if not exists admin_users (
    email              text primary key,
    password_hash      text,
    invite_hash        text,
    invite_expires_at  timestamptz,
    invited_at         timestamptz not null default now(),
    password_set_at    timestamptz,
    first_login_at     timestamptz,
    last_login_at      timestamptz,
    revoked_at         timestamptz,
    deleted_at         timestamptz,
    check (email = lower(email))
);

-- Only the backend (direct database connection) reads or writes this table.
alter table admin_users enable row level security;

-- Sessions and login codes remember which admin they belong to.
alter table admin_sessions add column if not exists email text;
alter table admin_login_codes add column if not exists email text;
