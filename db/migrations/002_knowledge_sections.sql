-- Knowledge the bot answers from, one section per row. The backend reads these at runtime.
create table if not exists knowledge_sections (
    id          uuid primary key default gen_random_uuid(),
    title       text not null check (char_length(title) between 1 and 120),
    body        text not null check (char_length(body) between 1 and 4000),
    position    integer not null default 0,
    enabled     boolean not null default true,
    updated_at  timestamptz not null default now()
);

-- Earlier versions of a section, so an edit can be undone.
create table if not exists knowledge_history (
    id          uuid primary key default gen_random_uuid(),
    section_id  uuid not null references knowledge_sections(id) on delete cascade,
    title       text not null,
    body        text not null,
    saved_at    timestamptz not null default now()
);

create index if not exists knowledge_history_section_idx on knowledge_history (section_id, saved_at desc);

-- Only the backend (direct database connection) reads or writes these. No public policies.
alter table knowledge_sections enable row level security;
alter table knowledge_history enable row level security;
