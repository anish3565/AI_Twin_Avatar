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
