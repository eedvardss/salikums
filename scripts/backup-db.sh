#!/usr/bin/env bash
# Write one compressed, checked copy of the database and keep the newest few.
# Works on the Mac (local defaults) and on the server (settings from the systemd unit).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/.runtime/backups}"
KEEP="${BACKUP_KEEP:-4}"
DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://atlas:atlas-local-dev@127.0.0.1:55432/atlas}"
MAC_PG_BIN=/opt/homebrew/opt/postgresql@17/bin
if [[ -d "$MAC_PG_BIN" ]]; then PATH="$MAC_PG_BIN:$PATH"; fi

umask 077
mkdir -p "$BACKUP_DIR"
backup="$BACKUP_DIR/atlas-$(date +%Y-%m-%d-%H%M).dump"
trap 'rm -f "$backup.partial"' EXIT

pg_dump --format=custom --compress=zstd:3 --file="$backup.partial" "${DATABASE_URL/+psycopg/}"
# A dump that cannot be listed cannot be restored: never let it replace a good one.
pg_restore --list "$backup.partial" > /dev/null
mv "$backup.partial" "$backup"

# Names sort by date, so everything before the newest KEEP files is old.
backups=("$BACKUP_DIR"/atlas-*.dump)
for ((i = 0; i < ${#backups[@]} - KEEP; i++)); do rm -f "${backups[i]}"; done
echo "Backed up to $backup ($(du -h "$backup" | cut -f1)); keeping the newest $KEEP."
