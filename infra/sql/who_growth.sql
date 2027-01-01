-- WHO growth reference tables. Schema only, from chakudya-api sql/012 and 018 to 027.
-- The rows are loaded with POST /<indicator>/bulk or the database move. Safe to run more than once.
create table if not exists public.bmi_for_age (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  age_months integer not null check (age_months between 61 and 228),
  sd_neg3 numeric not null,   -- BMI at -3 SD (kg/m2)
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, age_months)
);

create table if not exists public.who_hc_velocity (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  interval_start_months integer not null check (interval_start_months between 0 and 18),
  interval_end_months integer not null check (interval_end_months = interval_start_months + 6),
  sd_neg3 numeric not null,   -- 6-month HC increment (cm) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, interval_start_months)
);

create table if not exists public.who_length_velocity (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  interval_start_months integer not null check (interval_start_months between 0 and 18),
  interval_end_months integer not null check (interval_end_months = interval_start_months + 6),
  sd_neg3 numeric not null,   -- 6-month length increment (cm) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, interval_start_months)
);

create table if not exists public.who_weight_velocity (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  interval_start_months integer not null check (interval_start_months between 0 and 18),
  interval_end_months integer not null check (interval_end_months = interval_start_months + 6),
  delta_g numeric not null,   -- WHO shift so increments (which can be negative) fit the LMS transform
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,   -- 6-month weight increment (g) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, interval_start_months)
);

create table if not exists public.who_muac_for_age (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  age_months integer not null check (age_months between 3 and 60),
  age_days integer not null,   -- day row of the WHO daily table this month was taken from
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,    -- arm circumference (cm) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, age_months)
);

create table if not exists public.who_length_height_for_age (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  age_months integer not null check (age_months between 0 and 60),
  measured text not null check (measured in ('lying', 'standing')),
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,   -- length/height (cm) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, age_months, measured)
);

create table if not exists public.who_weight_for_age (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  age_months integer not null check (age_months between 0 and 120),
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,   -- weight (kg) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, age_months)
);

create table if not exists public.who_weight_for_length_height (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  measured text not null check (measured in ('lying', 'standing')),
  length_height_cm numeric(4, 1) not null check (length_height_cm between 45 and 120),
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,   -- weight (kg) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, measured, length_height_cm)
);

create table if not exists public.who_bmi_for_age_under_5 (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  age_months integer not null check (age_months between 0 and 60),
  measured text not null check (measured in ('lying', 'standing')),
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,   -- BMI (kg/m2) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, age_months, measured)
);

create table if not exists public.who_hc_for_age (
  id bigint generated always as identity primary key,
  sex text not null check (sex in ('girls', 'boys')),
  age_months integer not null check (age_months between 0 and 60),
  lms_l numeric not null,
  lms_m numeric not null,
  lms_s numeric not null,
  sd_neg3 numeric not null,   -- head circumference (cm) at -3 SD
  sd_neg2 numeric not null,
  sd_neg1 numeric not null,
  median numeric not null,
  sd_pos1 numeric not null,
  sd_pos2 numeric not null,
  sd_pos3 numeric not null,
  source text not null,
  created_at timestamptz not null default now(),
  unique (sex, age_months)
);

