#!/usr/bin/env bash
# Restores the newest backup into a throwaway database and folder to prove it works.
set -euo pipefail
latest=$(ls -1 /backups/cnr-*.dump.gpg | tail -n1)
name="${latest%.dump.gpg}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"; dropdb --if-exists restore_test' EXIT
decrypt() {
  [ -f "$1" ] || { echo "missing: $1"; exit 1; }
  gpg --batch --yes --pinentry-mode loopback --passphrase-fd 3 -o "$2" -d "$1" 3<<<"$BACKUP_PASSPHRASE"
}
count="select count(*) from information_schema.tables where table_schema='public'"

check_database() { # the copy, the live database
  decrypt "$1" "$tmp/$2.dump"
  dropdb --if-exists restore_test
  createdb restore_test
  pg_restore --exit-on-error --dbname=restore_test "$tmp/$2.dump"
  want=$(psql -d "$2" -Atc "$count")
  got=$(psql -d restore_test -Atc "$count")
  [ "$want" = "$got" ] || { echo "table count of $2 differs: $want vs $got"; exit 1; }
  echo "restore OK: $1 ($got tables)"
}

check_files() { # the copy, the live folder
  decrypt "$1" "$tmp/files.tar.gz"
  rm -rf "$tmp/files" && mkdir "$tmp/files"
  tar -C "$tmp/files" -xzf "$tmp/files.tar.gz"
  saved=0
  while IFS= read -r -d '' file; do
    cmp "$tmp/files/$file" "$2/$file" || { echo "file differs: $file"; exit 1; }
    saved=$((saved + 1))
  done < <(cd "$tmp/files" && find . -type f -print0)
  live=$(find "$2" -type f ! -name '*.part' ! -name '*.tmp' -printf x | wc -c)
  [ "$saved" = "$live" ] || { echo "file count of $2 differs: $live vs $saved"; exit 1; }
  echo "restore OK: $1 ($saved files)"
}

check_database "$latest" cnr
check_files "$name.files.tar.gz.gpg" /ragfiles
check_database "$name.lab.gpg" lab
check_files "$name.labfiles.tar.gz.gpg" /labdata
