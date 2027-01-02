-- What people said of NutriMind's answers. Safe to run more than once.
-- A changed mind is a new row, so read the view for totals.
create table if not exists public.nutrimind_feedback (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  fid text not null check (fid ~ '^[a-z0-9]{8,40}$'),
  rating text not null check (rating in ('up', 'down', 'none')),
  reason text not null default ''
    check (reason in ('', 'inaccurate', 'incomplete', 'unclear', 'other')),
  mode text not null default 'both' check (mode in ('both', 'general', 'clinical')),
  question text not null check (char_length(question) between 1 and 600),
  answer text not null default '' check (char_length(answer) <= 4000)
);
create index if not exists nutrimind_feedback_fid_idx
  on public.nutrimind_feedback (fid, created_at desc);

create or replace view public.nutrimind_feedback_latest as
  select distinct on (fid) * from public.nutrimind_feedback order by fid, created_at desc, id desc;
