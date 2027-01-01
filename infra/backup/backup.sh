#!/usr/bin/env bash
# Writes encrypted copies to /backups: the registry's database and uploaded documents, and the ML
# laboratory's database and files.
set -euo pipefail
name="/backups/cnr-$(date -u +%Y%m%dT%H%M%SZ)"
encrypt() {
  gpg --batch --yes --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 \
      -o "$1" 3<<<"$BACKUP_PASSPHRASE"
}
# After the databases, so every file they name is in the copy. tar answers 1 if a folder gained a
# file meanwhile, which is harmless.
files() {
  { tar -C "$1" --exclude='*.part' --exclude='*.tmp' -czf - . || [ $? -eq 1 ]; }
}
pg_dump --format=custom | encrypt "$name.dump.gpg.part"
pg_dump --format=custom lab | encrypt "$name.lab.gpg.part"
files /ragfiles | encrypt "$name.files.tar.gz.gpg.part"
files /labdata | encrypt "$name.labfiles.tar.gz.gpg.part"
for kind in labfiles.tar.gz files.tar.gz lab dump; do
  mv "$name.$kind.gpg.part" "$name.$kind.gpg"
done
echo "wrote $name.{dump,files.tar.gz,lab,labfiles.tar.gz}.gpg"
