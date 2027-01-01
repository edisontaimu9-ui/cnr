#!/usr/bin/env bash
# Restores the newest backup into a throwaway database and folder to prove it works.
set -euo pipefail
latest=$(ls -1 /backups/cnr-*.dump.gpg | tail -n1)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"; dropdb --if-exists restore_test' EXIT
decrypt() {
  gpg --batch --yes --pinentry-mode loopback --passphrase-fd 3 -o "$2" -d "$1" 3<<<"$BACKUP_PASSPHRASE"
}
decrypt "$latest" "$tmp/dump"
dropdb --if-exists restore_test
createdb restore_test
pg_restore --exit-on-error --dbname=restore_test "$tmp/dump"
count="select count(*) from information_schema.tables where table_schema='public'"
want=$(psql -Atc "$count")
got=$(psql -d restore_test -Atc "$count")
[ "$want" = "$got" ] || { echo "table count differs: $want vs $got"; exit 1; }

files="${latest%.dump.gpg}.files.tar.gz.gpg"
[ -f "$files" ] || { echo "no copy of the uploaded documents beside $latest"; exit 1; }
decrypt "$files" "$tmp/files.tar.gz"
mkdir "$tmp/files"
tar -C "$tmp/files" -xzf "$tmp/files.tar.gz"
saved=0
while IFS= read -r -d '' file; do
  cmp "$tmp/files/$file" "/ragfiles/$file" || { echo "document differs: $file"; exit 1; }
  saved=$((saved + 1))
done < <(cd "$tmp/files" && find . -type f -print0)
live=$(find /ragfiles -type f ! -name '*.part' -printf x | wc -c)
[ "$saved" = "$live" ] || { echo "document count differs: $live vs $saved"; exit 1; }
echo "restore OK: $latest ($got tables, $saved documents)"
