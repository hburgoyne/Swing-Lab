-- Private metadata only. No access for browser clients.
begin;
create schema swing_private;
revoke all on schema swing_private from public, anon, authenticated;
create table swing_private.batches (
  id text primary key check (id ~ '^[a-f0-9]{64}$'),
  bucket text not null, manifest_key text not null,
  source text not null, rights_note text,
  evaluation_allowed boolean not null default false,
  training_allowed boolean not null default false,
  created_at timestamptz not null default now(),
  unique(bucket, manifest_key)
);
create table swing_private.assets (
  batch_id text references swing_private.batches not null,
  relative_path text not null,
  bytes bigint not null check (bytes >= 0),
  sha256 text not null check (sha256 ~ '^[a-f0-9]{64}$'),
  primary key(batch_id, relative_path)
);
create table swing_private.golfers (
  id uuid primary key default gen_random_uuid(),
  split text check(split in ('development','validation','held_out'))
);
create table swing_private.sessions (
  id uuid primary key default gen_random_uuid(),
  golfer_id uuid not null references swing_private.golfers,
  batch_id text not null references swing_private.batches,
  calibration_key text, timing_notes text
);
create table swing_private.swings (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references swing_private.sessions,
  views jsonb not null, same_event boolean, synchronized boolean,
  club text, reference_metrics jsonb,
  check (synchronized is not true or same_event is true)
);
create table swing_private.assessments (
  id uuid primary key default gen_random_uuid(),
  swing_id uuid not null references swing_private.swings,
  stage text not null check(stage in ('perception','coaching','end_to_end')),
  origin text not null, version text not null, result jsonb not null,
  created_at timestamptz not null default now()
);
revoke all on all tables in schema swing_private from public, anon, authenticated;
do $$ declare t text; begin
  for t in select tablename from pg_tables where schemaname='swing_private' loop
    execute format('alter table swing_private.%I enable row level security', t);
  end loop;
end $$;
commit;
