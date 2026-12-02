#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PG_BIN="${PG_BIN:-/opt/homebrew/opt/postgresql@17/bin}"
# The cluster lives in .runtime/postgres; set PG_DATA (or make that a symlink) to use one elsewhere.
PG_DATA="${PG_DATA:-$ROOT/.runtime/postgres}"
# PostgreSQL refuses to start without a valid locale ("postmaster became multithreaded during startup").
export LC_ALL="${LC_ALL:-en_US.UTF-8}" LANG="${LANG:-en_US.UTF-8}"
mkdir -p "$ROOT/.runtime"
if [[ ! -x "$PG_BIN/postgres" ]]; then
  echo 'PostgreSQL 17 is required. Install it with brew install postgresql@17, or run docker compose up -d db.' >&2
  exit 1
fi
if [[ -L "$PG_DATA" && ! -e "$PG_DATA" ]]; then
  echo "$PG_DATA is a symlink to a missing folder: $(readlink "$PG_DATA")" >&2
  echo 'Point it at the existing cluster, or remove the symlink to create a new, empty one.' >&2
  exit 1
fi
if [[ ! -f "$PG_DATA/PG_VERSION" ]]; then
  echo "No database cluster at $PG_DATA: creating a new, EMPTY one." >&2
  echo "If your data lives elsewhere, stop and rerun with PG_DATA=/path/to/cluster (or symlink it here)." >&2
  umask 077
  PASSWORD_FILE="$(mktemp "$ROOT/.runtime/pg-password.XXXXXX")"
  trap 'rm -f "$PASSWORD_FILE"' EXIT
  printf '%s\n' 'atlas-local-dev' > "$PASSWORD_FILE"
  "$PG_BIN/initdb" -D "$PG_DATA" --username=atlas --pwfile="$PASSWORD_FILE" --auth-local=trust --auth-host=scram-sha-256 --encoding=UTF8 --locale=C
  rm -f "$PASSWORD_FILE"
  trap - EXIT
fi
if ! "$PG_BIN/pg_ctl" -D "$PG_DATA" status >/dev/null 2>&1; then
  "$PG_BIN/pg_ctl" -D "$PG_DATA" -l "$ROOT/.runtime/postgres.log" -o "-h 127.0.0.1 -p 55432 -k $ROOT/.runtime -c shared_buffers=256MB" start
fi
export PGPASSWORD=atlas-local-dev
if ! "$PG_BIN/psql" -h 127.0.0.1 -p 55432 -U atlas -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='atlas'" | grep -q 1; then
  "$PG_BIN/createdb" -h 127.0.0.1 -p 55432 -U atlas atlas
fi
"$PG_BIN/psql" -h 127.0.0.1 -p 55432 -U atlas -d atlas -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION IF NOT EXISTS pg_trgm;'
if [[ -f "$("$PG_BIN/pg_config" --sharedir)/extension/postgis.control" ]]; then
  "$PG_BIN/psql" -h 127.0.0.1 -p 55432 -U atlas -d atlas -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION IF NOT EXISTS postgis;'
else
  echo 'PostGIS is not installed for this PostgreSQL version. That is fine: the app does not use it yet.'
fi
