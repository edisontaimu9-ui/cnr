-- Anonymised nutrition screening records and the functions that count them. Safe to run more than once.
-- Privacy: no names, contacts, facility names, ids, exact dates or ages, or measurements. A row holds the
-- month, district, group, sex, age band, setting, an app label and the classified outcomes. submission_id
-- is a random token from the sending app, used only so that sending twice does not count twice.
create table if not exists public.surveillance_records (
  id               bigint generated always as identity primary key,
  submission_id    text        not null unique,
  observed_month   date        not null,                 -- first day of the month, never the exact date
  district         text        not null,
  region           text        not null,
  population_group text        not null
    check (population_group in ('under5', 'school_age', 'adolescent', 'adult', 'pregnant_lactating')),
  sex              text        not null default 'unknown'
    check (sex in ('female', 'male', 'unknown')),
  age_band         text        not null,
  setting          text,
  source           text,
  indicators       jsonb       not null default '{}'::jsonb,   -- {"stunting":"severe","anaemia_suspected":"no"}
  created_at       timestamptz not null default now()
);

create index if not exists surveillance_records_month_district_idx on public.surveillance_records (observed_month, district);
create index if not exists surveillance_records_group_month_idx    on public.surveillance_records (population_group, observed_month);

create or replace function public.surveillance_ingest(p_records jsonb)
returns integer
language plpgsql
as $$
declare
  n integer;
begin
  insert into public.surveillance_records
    (submission_id, observed_month, district, region, population_group, sex, age_band, setting, source, indicators)
  select x.submission_id, x.observed_month, x.district, x.region, x.population_group, x.sex, x.age_band,
         x.setting, x.source, coalesce(x.indicators, '{}'::jsonb)
  from jsonb_to_recordset(p_records) as x(
    submission_id text, observed_month date, district text, region text, population_group text,
    sex text, age_band text, setting text, source text, indicators jsonb
  )
  on conflict (submission_id) do nothing;
  get diagnostics n = row_count;
  return n;
end;
$$;

create or replace function public.surveillance_counts(
  p_from        date,
  p_to          date,
  p_group       text    default null,
  p_indicator   text    default null,
  p_district    text    default null,
  p_by_district boolean default false,
  p_by_month    boolean default false
)
returns table (month date, district text, region text, population_group text, indicator text, counts jsonb)
language sql
stable
as $$
  select t.month, t.district, t.region, t.population_group, t.indicator,
         jsonb_object_agg(t.status, t.n) as counts
  from (
    select case when p_by_month    then r.observed_month end as month,
           case when p_by_district then r.district       end as district,
           case when p_by_district then r.region         end as region,
           r.population_group,
           e.key   as indicator,
           e.value as status,
           count(*) as n
    from public.surveillance_records r
    cross join lateral jsonb_each_text(r.indicators) e
    where r.observed_month >= p_from
      and r.observed_month <= p_to
      and (p_group     is null or r.population_group = p_group)
      and (p_indicator is null or e.key = p_indicator)
      and (p_district  is null or r.district = p_district)
    group by 1, 2, 3, 4, 5, 6
  ) t
  group by t.month, t.district, t.region, t.population_group, t.indicator;
$$;

create or replace function public.surveillance_volume(
  p_from  date,
  p_to    date,
  p_group text default null
)
returns table (district text, region text, population_group text, setting text, n bigint, months_reporting bigint)
language sql
stable
as $$
  select r.district, r.region, r.population_group, coalesce(r.setting, 'unknown') as setting,
         count(*) as n, count(distinct r.observed_month) as months_reporting
  from public.surveillance_records r
  where r.observed_month >= p_from
    and r.observed_month <= p_to
    and (p_group is null or r.population_group = p_group)
  group by r.district, r.region, r.population_group, coalesce(r.setting, 'unknown');
$$;

-- One row per person for the ML laboratory. The API leaves out small groups before anything is sent.
create or replace function public.surveillance_training_rows(p_from date, p_to date, p_group text, p_limit integer)
returns table (observed_month date, district text, region text, sex text, age_band text, setting text,
               indicators jsonb)
language sql
stable
as $$
  select r.observed_month, r.district, r.region, r.sex, r.age_band, r.setting, r.indicators
  from public.surveillance_records r
  where r.observed_month between p_from and p_to
    and r.population_group = p_group
  limit p_limit;
$$;
