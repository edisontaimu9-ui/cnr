-- Fenton preterm growth chart LMS rows. Schema only: the rows are licensed (CC BY-NC-ND 4.0,
-- this application only, never shown to users or shared) and are loaded from a private seed.
-- Safe to run more than once.
create table if not exists public.fenton_preterm_lms (
  id bigint generated always as identity primary key,
  reference_year integer not null check (reference_year in (2013, 2025)),
  sex text not null check (sex in ('boys', 'girls')),
  metric text not null check (metric in ('weight', 'length', 'hc')),
  time_days numeric not null,
  l numeric not null,
  m numeric not null,
  s numeric not null,
  created_at timestamptz not null default now(),
  unique (reference_year, sex, metric, time_days)
);
