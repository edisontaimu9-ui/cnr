#!/usr/bin/env bash
# Writes encrypted copies of the database and the uploaded documents to /backups.
set -euo pipefail
name="/backups/cnr-$(date -u +%Y%m%dT%H%M%SZ)"
encrypt() {
  gpg --batch --yes --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 \
      -o "$1" 3<<<"$BACKUP_PASSPHRASE"
}
pg_dump --format=custom | encrypt "$name.dump.gpg.part"
# After the database, so every file a job names is in the copy. tar answers 1 if a folder
# gained a file meanwhile, which is harmless.
{ tar -C /ragfiles --exclude='*.part' -czf - . || [ $? -eq 1 ]; } | encrypt "$name.files.tar.gz.gpg.part"
mv "$name.files.tar.gz.gpg.part" "$name.files.tar.gz.gpg"
mv "$name.dump.gpg.part" "$name.dump.gpg"
echo "wrote $name.dump.gpg and $name.files.tar.gz.gpg"
