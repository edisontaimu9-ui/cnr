-- Favorites, recently viewed and the food log. Safe to run more than once.
-- user_id is the id the client picked with its developer in front (see auth/scope.py).
create table if not exists public.favorites (
  id bigint generated always as identity primary key,
  user_id text not null,
  resource_type text not null,
  resource_id bigint not null,
  created_at timestamptz not null default now(),
  unique (user_id, resource_type, resource_id)
);

create table if not exists public.view_history (
  id bigint generated always as identity primary key,
  user_id text not null,
  resource_type text not null,
  resource_id bigint not null,
  viewed_at timestamptz not null default now(),
  unique (user_id, resource_type, resource_id)
);
create index if not exists view_history_user_id_idx
  on public.view_history (user_id, viewed_at desc);

create table if not exists public.food_log_entries (
  id bigint generated always as identity primary key,
  user_id text not null,
  entry_date date not null default (now() at time zone 'Africa/Blantyre')::date,
  meal_type text not null check (meal_type in ('breakfast', 'lunch', 'snack', 'dinner')),
  food_name text,
  calories numeric not null check (calories >= 0),
  created_at timestamptz not null default now()
);
alter table public.food_log_entries
  alter column entry_date set default (now() at time zone 'Africa/Blantyre')::date;
create index if not exists food_log_entries_user_date_idx
  on public.food_log_entries (user_id, entry_date);
