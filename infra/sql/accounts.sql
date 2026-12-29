-- Accounts for /auth and /developer/keys. Safe to run more than once.
create table if not exists public.cnr_users (
  id uuid primary key default gen_random_uuid(),
  email text not null unique check (email = lower(email)),
  password_hash text,
  confirmed_at timestamptz,
  created_at timestamptz not null default now()
);
create table if not exists public.cnr_sessions (
  token_hash text primary key,
  user_id uuid not null references public.cnr_users (id) on delete cascade,
  expires_at timestamptz not null
);
create table if not exists public.cnr_email_links (
  token_hash text primary key,
  user_id uuid not null references public.cnr_users (id) on delete cascade,
  expires_at timestamptz not null
);
create table if not exists public.cnr_login_codes (
  code_hash text primary key,
  user_id uuid not null references public.cnr_users (id) on delete cascade,
  expires_at timestamptz not null
);
