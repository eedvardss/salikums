#!/usr/bin/env bash
# Replace the live database with a backup. Run as root on the server.
#   deploy/restore-db.sh /var/backups/salikums/atlas-2027-01-03-0330.dump
set -euo pipefail
DUMP="${1:?Usage: restore-db.sh <file.dump>}"

as_postgres() { runuser -u postgres -- "$@"; }

chown -R salikums:salikums /srv/salikums/.runtime
# Others may pass through, but not look around. Two folders belong to the Mac's weekly job and to the websites.
chmod 711 /srv/salikums/.runtime
chown -R salikums-sync:salikums-sync /srv/salikums/.runtime/planning-vectors
chown -R salikums-web:salikums-web /srv/salikums/.runtime/map-history
as_postgres dropdb --if-exists atlas_incoming
# The C locale matches the original database, so names keep sorting the same way.
as_postgres createdb --owner=atlas --template=template0 --encoding=UTF8 --locale=C atlas_incoming
# Read through a pipe: the postgres user has no access to the backup folder. Pipes rule out parallel restore.
as_postgres pg_restore --no-owner --role=atlas --exit-on-error --dbname=atlas_incoming < "$DUMP"
as_postgres psql -q atlas_incoming < "$(dirname "$0")/database-roles.sql"
as_postgres vacuumdb --analyze-only --quiet atlas_incoming

# Only now, with a complete copy ready, does the live database go away.
systemctl stop salikums-refresh.timer salikums-refresh.service salikums-api
as_postgres dropdb --if-exists atlas
as_postgres psql -qc 'ALTER DATABASE atlas_incoming RENAME TO atlas'
systemctl start salikums-api salikums-refresh.timer
echo 'Restored and live.'
