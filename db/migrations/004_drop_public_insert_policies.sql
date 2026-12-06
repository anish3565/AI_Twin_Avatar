-- Remove the public insert policies. The backend connects with its own database credentials,
-- which bypass row-level security, so it does not need them. Anonymous users get no access.
drop policy if exists "public can insert sessions" on sessions;
drop policy if exists "public can insert messages" on messages;
drop policy if exists "public can insert unknown questions" on unknown_questions;
drop policy if exists "public can insert events" on events;
drop policy if exists "public can insert visitors with consent" on visitors;
