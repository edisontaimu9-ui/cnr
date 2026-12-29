-- Safe to run more than once. Holds no request bodies or query strings.
-- Plan retention yourself, for example:
--   delete from public.fhir_audit_events where recorded < now() - interval '400 days';
create table if not exists public.fhir_audit_events (
  id text primary key,
  recorded timestamptz not null,
  outcome text not null check (outcome in ('0', '4', '8', '12')),
  action text not null check (action in ('C', 'R', 'U', 'D', 'E')),
  agent text,
  operation text not null,
  event jsonb not null
);
create index if not exists fhir_audit_events_recorded_idx
  on public.fhir_audit_events (recorded desc);
create index if not exists fhir_audit_events_outcome_idx
  on public.fhir_audit_events (outcome, recorded desc);
create index if not exists fhir_audit_events_agent_idx
  on public.fhir_audit_events (agent, recorded desc);
