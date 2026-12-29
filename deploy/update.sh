#!/usr/bin/env bash
# Put the newest version from GitHub live. Run as root on the server.
set -euo pipefail
APP=/srv/salikums
# root's own copy of the code: these scripts and the settings for /etc come from here, never from $APP.
TOOLS=/opt/salikums

# The newest version of this script first.
if [[ "${1:-}" != pulled ]]; then
  git -C "$TOOLS" pull --ff-only
  exec "$TOOLS/deploy/update.sh" pulled
fi

# git, npm and pip run other people's code, so they get an account that can reach nothing else.
as_builder() { runuser -u salikums-build -- env HOME=/var/lib/salikums-build "$@"; }

# Python and npm fail in a folder that user may not read, such as /root.
cd "$APP"
as_builder git pull --ff-only

[[ -d backend/.venv ]] || as_builder python3 -m venv backend/.venv
as_builder backend/.venv/bin/pip install --quiet -r backend/requirements.lock.txt
as_builder backend/.venv/bin/pip install --quiet --no-deps -e ./backend

as_builder npm ci --no-fund --no-audit

# The websites are built with these settings: the API's address and the links between the two designs.
set -a
# shellcheck source=/dev/null
. /etc/salikums/salikums.env
set +a

# Both sites get a link to log out.
export SITE_HAS_LOGIN=true

as_builder npm run build --workspace apps/web
# Only does something the first time: the browser's password pop-up made way for a login page.
"$TOOLS/deploy/site-password.sh" prepare /etc/salikums/caddy.env
# systemd reports Caddy as started even when it then stops over a mistake in its settings.
systemd-run --quiet --wait --pipe -p User=caddy -p LogsDirectory=caddy -p LogsDirectoryMode=0750 \
  -p EnvironmentFile=/etc/salikums/caddy.env caddy validate \
  --adapter caddyfile --config "$TOOLS/deploy/etc/caddy/Caddyfile"
"$TOOLS/deploy/apply-settings.sh"
systemctl enable salikums-login salikums-api salikums-web caddy
systemctl enable --now salikums-refresh.timer salikums-backup.timer reboot-if-needed.timer
systemctl restart salikums-login salikums-api salikums-web caddy
systemctl enable fail2ban
systemctl restart fail2ban

# Only now the second website, so a failed build here leaves the first one live and complete.
if [[ -n "${DARBGALDS_SITE_URL:-}" ]]; then
  as_builder npm run build --workspace apps/web-darbgalds
  systemctl enable salikums-web-darbgalds
  systemctl restart salikums-web-darbgalds
else
  systemctl disable --now salikums-web-darbgalds
fi
echo "Live: $(as_builder git log -1 --format='%h %s')"
