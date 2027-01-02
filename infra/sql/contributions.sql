-- Contributions made through PayChangu. Safe to run more than once.
-- Who paid is not kept here: names and emails go only to PayChangu, whose dashboard has them.
create table if not exists public.contributions (
  ref text primary key check (ref ~ '^cnr-[0-9a-f]{24}$'),
  created_at timestamptz not null default now(),
  amount numeric not null check (amount > 0),
  currency text not null check (currency in ('MWK', 'USD')),
  -- waiting: not paid yet, as far as we know. failed: PayChangu said so, but it can still be paid
  status text not null default 'waiting' check (status in ('waiting', 'paid', 'failed')),
  mode text not null default '', -- live or test, as PayChangu says
  method text not null default '', -- mobile money, card or bank
  receipt text not null default '', -- PayChangu's own reference
  checked_at timestamptz,
  paid_at timestamptz
);
create index if not exists contributions_created_idx on public.contributions (created_at desc);
