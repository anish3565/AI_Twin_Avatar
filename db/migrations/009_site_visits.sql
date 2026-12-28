-- Anonymous visit counts for the public twin site. No name, IP address or chat text is stored.
-- Browsers only add rows through the API; the public cannot read or write these tables. Safe to run more than once.
create table if not exists public.twin_page_visits (
  id uuid primary key default gen_random_uuid(),
  country text check (char_length(country) <= 2),
  device text check (char_length(device) <= 20),
  source text check (char_length(source) <= 200),
  mine boolean not null default false,
  created_at timestamptz not null default now()
);

-- Time on screen per browser tab, plus the chat modes tried in that tab. The id is made by the tab and forgotten when it closes.
create table if not exists public.twin_visit_times (
  id uuid primary key,
  seconds int not null check (seconds between 0 and 14400),
  modes text[] not null default '{}' check (cardinality(modes) <= 3),
  country text check (char_length(country) <= 2),
  device text check (char_length(device) <= 20),
  source text check (char_length(source) <= 200),
  mine boolean not null default false,
  created_at timestamptz not null default now()
);

-- One row per day once its digest has been sent, so the digest goes out only once.
create table if not exists public.twin_visit_digests (
  day date primary key,
  sent_at timestamptz not null default now()
);

create index if not exists twin_page_visits_created_idx on public.twin_page_visits (created_at);
create index if not exists twin_visit_times_created_idx on public.twin_visit_times (created_at);

alter table public.twin_page_visits enable row level security;
alter table public.twin_visit_times enable row level security;
alter table public.twin_visit_digests enable row level security;
revoke all on public.twin_page_visits, public.twin_visit_times, public.twin_visit_digests from anon, authenticated;
