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
SETTINGS=/etc/salikums

require_debian_13() {
  [[ $EUID -eq 0 ]] || { echo 'Run this as root.' >&2; exit 1; }
  # shellcheck source=/dev/null
  . /etc/os-release
  [[ "$ID" == debian && "$VERSION_ID" == 13 ]] || { echo 'This script expects Debian 13.' >&2; exit 1; }
}

add_signed_repository() { # name, key URL, repository line
  local key="/usr/share/keyrings/$1.gpg"
  curl -fsSL "$2" | gpg --dearmor --yes -o "$key"
  echo "deb [signed-by=$key] $3" > "/etc/apt/sources.list.d/$1.list"
}

install_packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y ca-certificates curl gnupg git rsync ufw unattended-upgrades \
    postgresql-17 python3-venv libarchive-tools
  # Security updates install by themselves only once this is on; the package leaves it off.
  printf 'APT::Periodic::%s "1";\n' Update-Package-Lists Unattended-Upgrade > /etc/apt/apt.conf.d/20auto-upgrades
  # Debian's own Node.js and Caddy are older than the versions this project needs.
  add_signed_repository nodesource https://deb.nodesource.com/gpgkey/nodesource.gpg.key \
    'https://deb.nodesource.com/node_22.x nodistro main'
  add_signed_repository caddy https://dl.cloudsmith.io/public/caddy/stable/gpg.key \
    'https://dl.cloudsmith.io/public/caddy/stable/deb/debian any-version main'
  apt-get update
  apt-get install -y nodejs caddy
}

close_the_firewall() {
  ufw allow OpenSSH
  ufw allow 80/tcp
  ufw allow 443
  if [[ "$DARBGALDS_ADDRESS" == *:* ]]; then ufw allow "${DARBGALDS_ADDRESS##*:}"; fi
  ufw --force enable
}

require_ssh_keys() {
  # Without a key on file this would lock the owner out.
  if [[ ! -s /root/.ssh/authorized_keys ]]; then
    echo 'WARNING: no SSH key in /root/.ssh/authorized_keys, so password logins stay enabled.' >&2
    return
  fi
  echo 'PasswordAuthentication no' > /etc/ssh/sshd_config.d/10-salikums.conf
  sshd -t
  systemctl reload ssh
}

create_user_and_folders() {
  id salikums &> /dev/null || useradd --system --home-dir "$APP" --shell /usr/sbin/nologin salikums
  install -d -o salikums -g salikums "$APP"
  install -d -o salikums -g salikums -m 700 /var/backups/salikums
  install -d -o root -g salikums -m 750 "$SETTINGS"
}

fetch_code() {
  [[ -d "$APP/.git" ]] || runuser -u salikums -- git clone "$REPOSITORY" "$APP"
  install -d -o salikums -g salikums "$APP/.runtime"
}

create_database() {
  cat > /etc/postgresql/17/main/conf.d/salikums.conf <<'CONF'
# Sized for a 16 GB server that also runs the websites and the imports.
shared_buffers = 4GB
effective_cache_size = 10GB
work_mem = 32MB
maintenance_work_mem = 1GB
random_page_cost = 1.1
CONF
  systemctl restart postgresql@17-main
  if [[ -f "$SETTINGS/salikums.env" ]]; then return; fi
  local password
  password="$(openssl rand -hex 24)"
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -q <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'atlas') THEN CREATE ROLE atlas LOGIN CREATEDB; END IF;
END \$\$;
ALTER ROLE atlas PASSWORD '$password';
SQL
  (umask 027 && sed "s/GENERATED/$password/" "$APP/deploy/salikums.env.example" > "$SETTINGS/salikums.env")
  chgrp salikums "$SETTINGS/salikums.env"
}

protect_sites_with_password() {
  if [[ ! -f "$SETTINGS/caddy.env" ]]; then
    local password
    password="$(openssl rand -hex 12)"
    (umask 077 && cat > "$SETTINGS/caddy.env" <<ENV
SITE_USER=salikums
SITE_PASSWORD_HASH=$(caddy hash-password --plaintext "$password")
ENV
    )
    echo "Website login (shown once, store it now): salikums / $password"
  fi
  install -d /etc/systemd/system/caddy.service.d
  printf '[Service]\nEnvironmentFile=%s/caddy.env\n' "$SETTINGS" > /etc/systemd/system/caddy.service.d/salikums.conf
}

set_addresses() {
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
  install_packages
  close_the_firewall
  require_ssh_keys
  create_user_and_folders
  fetch_code
  create_database
  protect_sites_with_password
  set_addresses
  "$APP/deploy/update.sh"
  echo 'Installed. Next, on the Mac: deploy/copy-data.sh <server>'
}

main
