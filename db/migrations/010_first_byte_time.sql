-- Records how long the first part of each streamed reply took to leave the server.
-- Safe to run more than once. Existing rows keep ttft_ms = null.
alter table messages
    add column if not exists ttft_ms integer;
