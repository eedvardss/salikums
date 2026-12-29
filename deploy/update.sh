#!/usr/bin/env bash
# Put the newest version from GitHub live. Run as root on the server.
set -euo pipefail
APP=/srv/salikums

as_app() { runuser -u salikums -- env HOME="$APP/.runtime" "$@"; }

# Python and npm fail in a folder the salikums user may not read, such as /root.
cd "$APP"
as_app git pull --ff-only

[[ -d backend/.venv ]] || as_app python3 -m venv backend/.venv
as_app backend/.venv/bin/pip install --quiet -r backend/requirements.lock.txt
as_app backend/.venv/bin/pip install --quiet --no-deps -e ./backend

as_app npm ci --no-fund --no-audit

# The websites are built with these settings: the API's address and the links between the two designs.
set -a
# shellcheck source=/dev/null
. /etc/salikums/salikums.env
set +a

as_app npm run build --workspace apps/web
# systemd reports Caddy as started even when it then stops over a mistake in its settings.
caddy validate --envfile /etc/salikums/caddy.env --adapter caddyfile --config deploy/etc/caddy/Caddyfile
# The check opens the log as root, which would keep Caddy itself out.
chown caddy:caddy /var/log/caddy/access.log
deploy/apply-settings.sh
systemctl enable salikums-api salikums-web caddy
systemctl enable --now salikums-refresh.timer salikums-backup.timer reboot-if-needed.timer
systemctl restart salikums-api salikums-web caddy
# After Caddy, which creates the log that fail2ban reads.
systemctl enable fail2ban
systemctl restart fail2ban

# Only now the second website, so a failed build here leaves the first one live and complete.
if [[ -n "${DARBGALDS_SITE_URL:-}" ]]; then
  as_app npm run build --workspace apps/web-darbgalds
  systemctl enable salikums-web-darbgalds
  systemctl restart salikums-web-darbgalds
else
  systemctl disable --now salikums-web-darbgalds
fi
echo "Live: $(as_app git log -1 --format='%h %s')"
