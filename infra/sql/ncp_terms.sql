-- The NCP terms that are not diagnoses: assessment, intervention, monitoring, and the etiology
-- categories. They belong to the Academy of Nutrition and Dietetics: tools/load_ncp_terms.py loads them
-- from a private file. The diagnoses are in ncp_diagnosis_terms (clinical_reference.sql).
create table if not exists public.ncp_terms (
  code             text primary key,
  term             text not null,
  class_name       text not null,
  parent_code      text references public.ncp_terms (code) deferrable initially deferred,
  anduid           text not null unique check (anduid ~ '^[0-9]{5}$'),
  specify_required boolean not null default false,
  edition          text not null default '2020',
  created_at       timestamptz not null default now()
);
