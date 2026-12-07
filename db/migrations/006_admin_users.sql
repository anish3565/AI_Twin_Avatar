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
