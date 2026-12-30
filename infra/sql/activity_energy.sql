-- kcal per hour by body weight, one row per activity and type. Schema only: the values are a
-- copyrighted textbook table and are loaded from a private seed.
-- suspect_weights_lb lists cells that look like misprints; the API leaves them out.
-- Safe to run more than once.
create table if not exists public.activity_energy_expenditure (
  id bigint generated always as identity primary key,
  activity text not null,
  type text not null,
  kcal_110 integer not null check (kcal_110 > 0),
  kcal_130 integer not null check (kcal_130 > 0),
  kcal_150 integer not null check (kcal_150 > 0),
  kcal_170 integer not null check (kcal_170 > 0),
  kcal_190 integer not null check (kcal_190 > 0),
  kcal_210 integer not null check (kcal_210 > 0),
  kcal_230 integer not null check (kcal_230 > 0),
  kcal_250 integer not null check (kcal_250 > 0),
  suspect_weights_lb integer[] not null default '{}',
  source text not null default 'Krause and Mahan''s Food and the Nutrition Care Process, 16th ed., Appendix 10',
  created_at timestamptz not null default now(),
  unique (activity, type)
);
