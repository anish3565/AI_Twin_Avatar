-- Admin login sessions. The cookie holds an id that must be listed here, so logging out revokes it.
create table if not exists admin_sessions (
    id          text primary key,
    expires_at  timestamptz not null,
    created_at  timestamptz not null default now()
);

create index if not exists admin_sessions_expires_idx on admin_sessions (expires_at);

-- Only the backend (direct database connection) reads or writes this table.
alter table admin_sessions enable row level security;
