#!/usr/bin/env bash
# Writes an encrypted dump of the database to /backups.
set -euo pipefail
out="/backups/cnr-$(date -u +%Y%m%dT%H%M%SZ).dump.gpg"
pg_dump --format=custom |
  gpg --batch --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 \
      -o "$out.part" 3<<<"$BACKUP_PASSPHRASE"
mv "$out.part" "$out"
echo "wrote $out"
