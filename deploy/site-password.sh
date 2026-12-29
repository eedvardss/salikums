#!/usr/bin/env bash
# The passwords of the website. Run as root on the server:
#   site-password.sh list           show their names
#   site-password.sh set cv         add a password called "cv", or change it
#   site-password.sh remove cv      switch it off
# Changing or removing one signs out everyone who used it, and nobody else.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m login.manage "$@"
# The login page reads the passwords when it starts.
if [[ "$1" == set || "$1" == remove ]]; then systemctl restart salikums-login; fi
