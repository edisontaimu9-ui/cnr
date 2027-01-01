-- What GET /admin/monitoring and /admin/usage read. Safe to run more than once. Counts and route
-- names only: no keys, addresses, query strings or bodies. The worker keeps request_log for 30
-- days and route_usage for 400.
create table if not exists public.request_log (
  id          bigint generated always as identity primary key,
  at          timestamptz not null default now(),
  request_id  text,
  method      text not null,
  route       text not null,  -- ids replaced, e.g. /foods/:id
  status      integer not null,
  duration_ms integer not null,
  kind        text not null check (kind in ('error', 'slow', 'both')),
  cache       text
);
create index if not exists request_log_at_idx on public.request_log (at desc);

create table if not exists public.route_usage (
  day      date not null,  -- Malawi's calendar day
  method   text not null,
  route    text not null,
  calls    bigint not null default 0,
  errors   bigint not null default 0,
  total_ms bigint not null default 0,
  primary key (day, method, route)
);
-- How many requests took up to this many milliseconds, for an estimated p95.
alter table public.route_usage add column if not exists ms_le_50 bigint not null default 0;
alter table public.route_usage add column if not exists ms_le_100 bigint not null default 0;
alter table public.route_usage add column if not exists ms_le_250 bigint not null default 0;
alter table public.route_usage add column if not exists ms_le_500 bigint not null default 0;
alter table public.route_usage add column if not exists ms_le_1000 bigint not null default 0;
alter table public.route_usage add column if not exists ms_le_2500 bigint not null default 0;
alter table public.route_usage add column if not exists ms_le_5000 bigint not null default 0;
alter table public.route_usage add column if not exists ms_gt_5000 bigint not null default 0;

create or replace function public.bump_route_usage(p_method text, p_route text, p_error boolean, p_ms integer)
returns void
language sql
as $$
  insert into public.route_usage (day, method, route, calls, errors, total_ms,
                           ms_le_50, ms_le_100, ms_le_250, ms_le_500, ms_le_1000, ms_le_2500, ms_le_5000, ms_gt_5000)
  values ((now() at time zone 'Africa/Blantyre')::date, p_method, p_route, 1,
          case when p_error then 1 else 0 end, greatest(p_ms, 0),
          case when p_ms <= 50 then 1 else 0 end,
          case when p_ms > 50   and p_ms <= 100  then 1 else 0 end,
          case when p_ms > 100  and p_ms <= 250  then 1 else 0 end,
          case when p_ms > 250  and p_ms <= 500  then 1 else 0 end,
          case when p_ms > 500  and p_ms <= 1000 then 1 else 0 end,
          case when p_ms > 1000 and p_ms <= 2500 then 1 else 0 end,
          case when p_ms > 2500 and p_ms <= 5000 then 1 else 0 end,
          case when p_ms > 5000 then 1 else 0 end)
  on conflict (day, method, route) do update
    set calls      = route_usage.calls + 1,
        errors     = route_usage.errors + case when p_error then 1 else 0 end,
        total_ms   = route_usage.total_ms + greatest(p_ms, 0),
        ms_le_50   = route_usage.ms_le_50   + excluded.ms_le_50,
        ms_le_100  = route_usage.ms_le_100  + excluded.ms_le_100,
        ms_le_250  = route_usage.ms_le_250  + excluded.ms_le_250,
        ms_le_500  = route_usage.ms_le_500  + excluded.ms_le_500,
        ms_le_1000 = route_usage.ms_le_1000 + excluded.ms_le_1000,
        ms_le_2500 = route_usage.ms_le_2500 + excluded.ms_le_2500,
        ms_le_5000 = route_usage.ms_le_5000 + excluded.ms_le_5000,
        ms_gt_5000 = route_usage.ms_gt_5000 + excluded.ms_gt_5000;
$$;

-- One row every five minutes from the worker, for GET /admin/health-history. Kept for 30 days.
create table if not exists public.health_checks (
  id          bigint generated always as identity primary key,
  at          timestamptz not null default now(),
  status      text not null check (status in ('healthy', 'degraded')),
  duration_ms integer not null default 0,
  services    jsonb not null default '{}'::jsonb
);
create index if not exists health_checks_at_idx on public.health_checks (at desc);

-- Failed calls to outside services (Cohere, Groq) per Malawi day.
create table if not exists public.upstream_failures (
  day      date not null,
  service  text not null,
  failures bigint not null default 0,
  primary key (day, service)
);
