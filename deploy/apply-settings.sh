#!/usr/bin/env bash
# Copy deploy/etc to /etc and make it active. Run as root; install.sh and update.sh do so.
# Caddy, the websites, the API and PostgreSQL are restarted by those scripts, not here.
set -euo pipefail
cd "$(dirname "$0")"

# Check the SSH settings before they are in place: a mistake there would lock the owner out.
sshd -t -f etc/ssh/sshd_config.d/10-salikums.conf
cp -R --no-preserve=all etc/. /etc/
sshd -t
systemctl reload ssh

sysctl --quiet --system
systemd-tmpfiles --create salikums.conf
systemctl daemon-reload
systemctl restart systemd-journald
