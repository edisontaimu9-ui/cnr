-- Clinical reference values and the nutrition diagnosis terms. Schema only: the rows come from
-- books and guidelines, so they are never in this repo. Safe to run more than once.
create table if not exists public.clinical_reference_values (
  id            bigint generated always as identity primary key,
  condition     text not null,
  topic         text not null,
  item_key      text not null,
  band_min      numeric,
  band_max      numeric,
  min_inclusive boolean not null default true,
  max_inclusive boolean not null default false,
  value         jsonb not null,
  unit          text,
  source        text not null,
  notes         text,
  sort_order    integer not null default 0,
  active        boolean not null default true,
  updated_at    timestamptz not null default now(),
  unique (condition, topic, item_key)
);

create table if not exists public.ncp_diagnosis_terms (
  code                text primary key,
  term                text not null,
  domain              text not null check (domain in
    ('intake', 'clinical', 'behavioral-environmental', 'other')),
  domain_prefix       text not null check (domain_prefix in ('NI', 'NC', 'NB', 'NO')),
  class_number        text not null,
  class_name          text not null,
  class_definition    text,
  parent_class_number text,
  specify_required    boolean not null default false,
  use_with_caution    boolean not null default false,
  specify_options     text[],
  edition             text not null default '2020',
  created_at          timestamptz not null default now()
);

-- For a database made before the 2020 edition. Only that one is used, because the same code can mean
-- another thing in the 2006 edition. tools/load_ncp_terms.py loads the rows.
delete from public.ncp_diagnosis_terms where edition = '2006';
alter table public.ncp_diagnosis_terms alter column edition set default '2020',
  drop constraint if exists ncp_diagnosis_terms_domain_check,
  add constraint ncp_diagnosis_terms_domain_check
    check (domain in ('intake', 'clinical', 'behavioral-environmental', 'other')),
  drop constraint if exists ncp_diagnosis_terms_domain_prefix_check,
  add constraint ncp_diagnosis_terms_domain_prefix_check
    check (domain_prefix in ('NI', 'NC', 'NB', 'NO'));
