#!/bin/sh
# Mounted disks arrive root-owned. Fix ownership, then drop to the unprivileged user.
# With arguments it runs those instead of the API, e.g. python -m app.worker
set -e
[ $# -gt 0 ] || set -- uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
mkdir -p /srv/data
if [ "$(id -u)" = "0" ]; then
  chown -R appuser:appuser /srv/data || true
  exec setpriv --reuid=appuser --regid=appuser --init-groups "$@"
fi
exec "$@"
