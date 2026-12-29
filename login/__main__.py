"""Start the login service: python3 -m login"""

import os
import signal
import sys
from pathlib import Path

from .limits import Limiter
from .pages import load_designs
from .passwords import read_passwords
from .server import LoginServer


def main():
    # systemd runs the service as the first process of its own small world, and there a stop signal
    # without a handler is ignored: every restart would take a minute and a half.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    # systemd hands the service a private copy of root's password file.
    folder = os.environ.get("CREDENTIALS_DIRECTORY", "/etc/salikums")
    passwords = read_passwords(Path(folder, "site-passwords").read_text(encoding="utf-8"))
    port = int(os.environ.get("LOGIN_PORT", "8200"))
    LoginServer(("127.0.0.1", port), passwords, load_designs(), Limiter()).serve_forever()


if __name__ == "__main__":
    main()
