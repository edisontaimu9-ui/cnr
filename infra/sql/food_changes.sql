-- Every change made to public.foods through the API. Safe to run more than once.
-- A copy from the old database, or SQL typed on the server, is not seen here.
create table if not exists public.food_changes (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  food_id bigint not null,
  food_name text, -- as it was then, or for a new food as it became
  action text not null check (action in ('added', 'changed', 'deleted')),
  actor text not null, -- the admin's email, or the name of the key
  before jsonb, -- changed: only the values that differ. deleted: the whole row
  after jsonb, -- changed: only the values that differ. added: the whole row
  undoes bigint references public.food_changes (id) -- set if this put an older change back
);
create index if not exists food_changes_food_idx on public.food_changes (food_id, id desc);
