#!/usr/bin/env bash
# Copy the database and the map data from this Mac to the server.
#   deploy/copy-data.sh root@203.0.113.10
# The server keeps its old database until the new one has been restored completely.
set -euo pipefail
SERVER="${1:?Usage: copy-data.sh root@<server>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# Left out: the local database files (sent as a dump), folders that refill themselves or that only
# offline tools read, and state that belongs to one machine.
LOCAL_ONLY=(
  'postgres*' '.s.PGSQL*' 'backups' '*.log' 'api.json' 'web.json' '*-logs'
  'reality-tiles' 'design-prototypes'
  # Crawler work files. The site shows only the "published" folder in there, which is let through below.
  'company-web/*'
  # Shareholder lists the register has withdrawn; they must not travel to a server.
  'ur-source/stockholders*'
  'refresh/approved.json' 'refresh/lock' 'refresh/logs'
)

BACKUP_DIR="$ROOT/.runtime/backups" "$ROOT/scripts/backup-db.sh"
dumps=("$ROOT"/.runtime/backups/atlas-*.dump)
newest="${dumps[${#dumps[@]} - 1]}"

rsync -az --partial --stats --include='company-web/published' "${LOCAL_ONLY[@]/#/--exclude=}" "$ROOT/.runtime/" "$SERVER:/srv/salikums/.runtime/"
rsync -a --partial "$newest" "$SERVER:/var/backups/salikums/from-mac.dump"
ssh "$SERVER" /opt/salikums/deploy/restore-db.sh /var/backups/salikums/from-mac.dump
