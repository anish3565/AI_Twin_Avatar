-- Invites now send a temporary password instead of a setup code, so the code columns are no longer used.
alter table admin_users drop column if exists invite_hash;
alter table admin_users drop column if exists invite_expires_at;
