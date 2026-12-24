#!/usr/bin/env bash
# Put the newest version from GitHub live. Run as root on the server.
set -euo pipefail
APP=/srv/salikums

as_app() { runuser -u salikums -- env HOME="$APP/.runtime" "$@"; }

as_app git -C "$APP" pull --ff-only

[[ -d "$APP/backend/.venv" ]] || as_app python3 -m venv "$APP/backend/.venv"
as_app "$APP/backend/.venv/bin/pip" install --quiet -r "$APP/backend/requirements.lock.txt"
as_app "$APP/backend/.venv/bin/pip" install --quiet --no-deps -e "$APP/backend"

as_app npm --prefix "$APP/apps/web" ci --no-fund --no-audit
(
  set -a
  # shellcheck source=/dev/null
  . /etc/salikums/salikums.env
  as_app npm --prefix "$APP/apps/web" run build
)

install -m 644 "$APP"/deploy/systemd/* /etc/systemd/system/
install -m 644 "$APP/deploy/Caddyfile" /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable salikums-api salikums-web caddy
systemctl enable --now salikums-refresh.timer salikums-backup.timer
systemctl restart salikums-api salikums-web caddy
echo "Live: $(git -c safe.directory="$APP" -C "$APP" log -1 --format='%h %s')"
