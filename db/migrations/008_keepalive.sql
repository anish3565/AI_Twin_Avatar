-- Keepalive for the free Supabase plan. A scheduled workflow reads this table so the project is not paused for inactivity.
-- Safe to run more than once.
create table if not exists public.keepalive (id int primary key, note text);
insert into public.keepalive values (1, 'ping') on conflict do nothing;
alter table public.keepalive enable row level security;
drop policy if exists "anon can read keepalive" on public.keepalive;
create policy "anon can read keepalive" on public.keepalive for select to anon using (true);
