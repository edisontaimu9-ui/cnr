#!/usr/bin/env bash
# Restores the newest backup into a throwaway database to prove it works.
set -euo pipefail
latest=$(ls -1 /backups/cnr-*.dump.gpg | tail -n1)
tmp=$(mktemp)
trap 'rm -f "$tmp"; dropdb --if-exists restore_test' EXIT
gpg --batch --yes --pinentry-mode loopback --passphrase-fd 3 -o "$tmp" -d "$latest" 3<<<"$BACKUP_PASSPHRASE"
dropdb --if-exists restore_test
createdb restore_test
pg_restore --exit-on-error --dbname=restore_test "$tmp"
count="select count(*) from information_schema.tables where table_schema='public'"
want=$(psql -Atc "$count")
got=$(psql -d restore_test -Atc "$count")
[ "$want" = "$got" ] || { echo "table count differs: $want vs $got"; exit 1; }
echo "restore OK: $latest ($got tables)"
