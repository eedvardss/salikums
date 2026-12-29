"""Start the login service: python3 -m login"""

import os
from pathlib import Path

from .limits import Limiter
from .pages import load_designs
from .passwords import read_passwords
from .server import LoginServer


def main():
    # systemd hands the service a private copy of root's password file.
    folder = os.environ.get("CREDENTIALS_DIRECTORY", "/etc/salikums")
    passwords = read_passwords(Path(folder, "site-passwords").read_text(encoding="utf-8"))
    port = int(os.environ.get("LOGIN_PORT", "8200"))
    LoginServer(("127.0.0.1", port), passwords, load_designs(), Limiter()).serve_forever()


if __name__ == "__main__":
    main()
