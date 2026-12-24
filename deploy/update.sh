#!/usr/bin/env bash
# Put the newest version from GitHub live. Run as root on the server.
set -euo pipefail
APP=/srv/salikums

as_app() { runuser -u salikums -- env HOME="$APP/.runtime" "$@"; }

as_app git -C "$APP" pull --ff-only

[[ -d "$APP/backend/.venv" ]] || as_app python3 -m venv "$APP/backend/.venv"
as_app "$APP/backend/.venv/bin/pip" install --quiet -r "$APP/backend/requirements.lock.txt"
as_app "$APP/backend/.venv/bin/pip" install --quiet --no-deps -e "$APP/backend"

as_app npm --prefix "$APP" ci --no-fund --no-audit

# The websites are built with these settings: the API's address and the links between the two designs.
set -a
# shellcheck source=/dev/null
. /etc/salikums/salikums.env
set +a

as_app npm --prefix "$APP" run build --workspace apps/web
# systemd reports Caddy as started even when it then stops over a mistake in its settings.
caddy validate --envfile /etc/salikums/caddy.env --adapter caddyfile --config "$APP/deploy/Caddyfile"
install -m 644 "$APP"/deploy/systemd/* /etc/systemd/system/
install -m 644 "$APP/deploy/Caddyfile" /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable salikums-api salikums-web caddy
systemctl enable --now salikums-refresh.timer salikums-backup.timer
systemctl restart salikums-api salikums-web caddy

# Only now the second website, so a failed build here leaves the first one live and complete.
if [[ -n "${DARBGALDS_SITE_URL:-}" ]]; then
  as_app npm --prefix "$APP" run build --workspace apps/web-darbgalds
  systemctl enable salikums-web-darbgalds
  systemctl restart salikums-web-darbgalds
else
  systemctl disable --now salikums-web-darbgalds
fi
echo "Live: $(git -c safe.directory="$APP" -C "$APP" log -1 --format='%h %s')"
