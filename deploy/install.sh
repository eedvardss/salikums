#!/usr/bin/env bash
# Prepare a fresh Debian 13 server for Salikums. Run as root; safe to run again.
#   ./install.sh atlas.example.com                          the original design
#   ./install.sh atlas.example.com darbgalds.example.com    both designs
#   ./install.sh atlas.example.com atlas.example.com:8443   both designs with only one domain
# The addresses named are the ones that run: a rerun can add, change or drop the second one.
set -euo pipefail
SITE_ADDRESS="${1:?Usage: install.sh <domain> [<domain for Darbgalds>], both already pointing at this server}"
DARBGALDS_ADDRESS="${2:-}"
REPOSITORY="${REPOSITORY:-https://github.com/eedvardss/salikums.git}"
APP=/srv/salikums
# root runs scripts only from its own copy of the code, which no service and no build can change.
TOOLS=/opt/salikums
SETTINGS=/etc/salikums

require_debian_13() {
  [[ $EUID -eq 0 ]] || { echo 'Run this as root.' >&2; exit 1; }
  # shellcheck source=/dev/null
  . /etc/os-release
  [[ "$ID" == debian && "$VERSION_ID" == 13 ]] || { echo 'This script expects Debian 13.' >&2; exit 1; }
}

add_signed_repository() { # name, key URL, key fingerprint, repository line
  local key="/usr/share/keyrings/$1.gpg"
  curl -fsSL "$2" | gpg --dearmor --yes -o "$key"
  if [[ "$(gpg --show-keys --with-colons "$key" 2> /dev/null | awk -F: '/^fpr/ {print $10; exit}')" != "$3" ]]; then
    rm "$key"
    echo "The signing key of $1 has changed. Find out why before you go on." >&2
    exit 1
  fi
  echo "deb [signed-by=$key] $4" > "/etc/apt/sources.list.d/$1.list"
}

install_packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y ca-certificates curl gnupg git rsync ufw nftables fail2ban python3-systemd \
    unattended-upgrades needrestart postgresql-17 python3-venv libarchive-tools
  # Debian's own Node.js and Caddy are older than the versions this project needs.
  add_signed_repository nodesource https://deb.nodesource.com/gpgkey/nodesource.gpg.key \
    6F71F525282841EEDAF851B42F59B5F99B1BE0B4 \
    'https://deb.nodesource.com/node_22.x nodistro main'
  add_signed_repository caddy https://dl.cloudsmith.io/public/caddy/stable/gpg.key \
    65760C51EDEA2017CEA2CA15155B6D79CA56EA34 \
    'https://dl.cloudsmith.io/public/caddy/stable/deb/debian any-version main'
  apt-get update
  apt-get install -y nodejs caddy
}

close_the_firewall() {
  ufw default deny incoming
  ufw allow OpenSSH
  ufw allow 80/tcp
  ufw allow 443/tcp
  if [[ "$DARBGALDS_ADDRESS" == *:* ]]; then ufw allow "${DARBGALDS_ADDRESS##*:}/tcp"; fi
  ufw --force enable
}

require_ssh_key() {
  # apply-settings.sh switches password logins off. Without a key on file that would lock the owner out.
  if [[ ! -s /root/.ssh/authorized_keys ]]; then
    echo 'Put your SSH key into /root/.ssh/authorized_keys first; password logins are about to be switched off.' >&2
    exit 1
  fi
}

create_users_and_folders() {
  local name
  # The API and the refresh; the websites; and git, npm and pip during an update.
  for name in salikums salikums-web salikums-build; do
    id "$name" &> /dev/null || useradd --system --home-dir "/var/lib/$name" --shell /usr/sbin/nologin "$name"
  done
  install -d -o salikums-build -g salikums-build -m 700 /var/lib/salikums-build
  # For the Mac's weekly job. SSH needs a shell to start the one command each of them may run.
  for name in salikums-sync salikums-backup; do
    id "$name" &> /dev/null || useradd --system --home-dir / --shell /bin/sh "$name"
  done
  install -d -m 755 /etc/ssh/salikums-keys
  install -d -o salikums-build -g salikums-build "$APP"
  install -d -o salikums-backup -g salikums-backup -m 700 /var/backups/salikums
  install -d -m 700 "$SETTINGS"
}

fetch_code() {
  [[ -d "$TOOLS/.git" ]] || git clone "$REPOSITORY" "$TOOLS"
  [[ -d "$APP/.git" ]] || runuser -u salikums-build -- git clone "$REPOSITORY" "$APP"
  # Others may pass through, to the one folder the weekly job writes, but not look around.
  install -d -o salikums -g salikums -m 711 "$APP/.runtime"
  install -d -o salikums-sync -g salikums-sync "$APP/.runtime/planning-vectors"
  install -d -o salikums-web -g salikums-web "$APP/.runtime/map-history"
}

create_database() {
  systemctl restart postgresql@17-main
  local database
  database="$(runuser -u postgres -- psql -tAc "SELECT coalesce(max(datname), 'postgres') FROM pg_database WHERE datname = 'atlas'")"
  runuser -u postgres -- psql -q "$database" < "$TOOLS/deploy/database-roles.sql"
  if [[ -f "$SETTINGS/database.env" ]]; then return; fi
  local password
  password="$(openssl rand -hex 24)"
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -q <<< "ALTER ROLE atlas PASSWORD '$password'"
  (umask 077 && echo "DATABASE_URL=postgresql+psycopg://atlas:$password@127.0.0.1:5432/atlas" > "$SETTINGS/database.env")
}

protect_sites_with_password() {
  if [[ ! -f "$SETTINGS/caddy.env" ]]; then
    local password
    password="$(openssl rand -hex 12)"
    (umask 077 && cat > "$SETTINGS/caddy.env" <<ENV
SITE_USER=salikums
SITE_PASSWORD_HASH=$(caddy hash-password <<< "$password")
ENV
    )
    echo "Website login (shown once, store it now): salikums / $password"
  fi
}

set_addresses() {
  [[ -f "$SETTINGS/salikums.env" ]] || install -m 600 "$TOOLS/deploy/salikums.env.example" "$SETTINGS/salikums.env"
  sed -i '/_ADDRESS=/d' "$SETTINGS/caddy.env"
  printf 'SITE_ADDRESS=%s\nDARBGALDS_ADDRESS=%s\n' "$SITE_ADDRESS" "$DARBGALDS_ADDRESS" >> "$SETTINGS/caddy.env"
  sed -i '/^[A-Z]*_SITE_URL=/d' "$SETTINGS/salikums.env"
  if [[ -n "$DARBGALDS_ADDRESS" ]]; then
    printf 'ORIGINAL_SITE_URL=https://%s\nDARBGALDS_SITE_URL=https://%s\n' "$SITE_ADDRESS" "$DARBGALDS_ADDRESS" \
      >> "$SETTINGS/salikums.env"
  fi
}

main() {
  if [[ "$SITE_ADDRESS" == "$DARBGALDS_ADDRESS" ]]; then echo 'Each design needs its own address.' >&2; exit 1; fi
  require_debian_13
  require_ssh_key
  install_packages
  close_the_firewall
  create_users_and_folders
  fetch_code
  "$TOOLS/deploy/apply-settings.sh"
  create_database
  protect_sites_with_password
  set_addresses
  "$TOOLS/deploy/update.sh"
  echo 'Installed. Next, on the Mac: deploy/copy-data.sh <server>'
}

main
