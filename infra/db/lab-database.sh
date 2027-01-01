#!/usr/bin/env bash
# Gives the ML laboratory its own database and its own user, who cannot open the registry's. Postgres
# runs this when it first starts. On a server that already has its data: make lab-database
set -euo pipefail
psql -v ON_ERROR_STOP=1 -v pw="${LAB_DB_PASSWORD:?set it in .env}" -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
select 'create role lab login' where not exists (select from pg_roles where rolname = 'lab') \gexec
alter role lab password :'pw';
select 'create database lab owner lab' where not exists (select from pg_database where datname = 'lab') \gexec
revoke connect on database cnr, lab from public;
SQL
