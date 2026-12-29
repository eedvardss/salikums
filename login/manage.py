"""Add, change, remove and list the website's passwords. Used through deploy/site-password.sh."""

import argparse
import getpass
import os
import re
import secrets
import sys
from pathlib import Path

from . import hashes
from .passwords import (
    LONGEST,
    NAME,
    find_password,
    read_passwords,
    with_new_key,
    write_passwords,
)

FILE = Path(os.environ.get("SITE_PASSWORDS", "/etc/salikums/site-passwords"))
SHORTEST = 12


def _read():
    return read_passwords(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}


def _write(passwords):
    """In one step, so the file is never half written, and readable by root alone."""
    new = FILE.with_name(f"{FILE.name}.new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(write_passwords(passwords))
        file.flush()
        os.fsync(file.fileno())
    new.replace(FILE)


def _ask():
    """The new password, and whether it was made up here."""
    given = getpass.getpass("New password (leave empty to have one made up): ")
    if not given:
        return secrets.token_hex(12), True
    if not SHORTEST <= len(given) <= LONGEST:
        sys.exit(f"Use {SHORTEST} to {LONGEST} characters. Nothing was changed.")
    if getpass.getpass("Once more: ") != given:
        sys.exit("The two are not the same. Nothing was changed.")
    return given, False


def set_password(name):
    if not NAME.fullmatch(name):
        sys.exit("A name has small letters, digits and hyphens, and starts with a letter.")
    passwords = _read()
    others = {other: p for other, p in passwords.items() if other != name}
    password, made_up = _ask()
    if find_password(others, password):
        sys.exit("Another name already has this password. Nothing was changed.")
    passwords[name] = with_new_key(name, hashes.new_hash(password))
    _write(passwords)
    print(f"Saved '{name}'. Everyone who used its old password is signed out.")
    if made_up:
        print(f"Its password, shown only now: {password}")


def remove_password(name):
    passwords = _read()
    if name not in passwords:
        sys.exit(f"There is no password called '{name}'.")
    if len(passwords) == 1:
        sys.exit("This is the only password. Add another one first, or nobody can sign in.")
    del passwords[name]
    _write(passwords)
    print(f"Removed '{name}'. Everyone who used it is signed out.")


def list_passwords():
    print("\n".join(_read()))


def prepare(caddy_settings):
    """The first password, once: the one the browser's pop-up asked for, or a new one."""
    if FILE.exists():
        return
    settings = Path(caddy_settings)
    text = settings.read_text(encoding="utf-8") if settings.exists() else ""
    old = re.search(r"^SITE_PASSWORD_HASH=(\S+)$", text, re.MULTILINE)
    password = secrets.token_hex(12)
    entry = with_new_key("owner", old[1] if old else hashes.new_hash(password))
    # Read back first: a kind of hash this service does not know must not replace anything.
    _write(read_passwords(write_passwords({"owner": entry})))
    if old:
        print("The website's password stays the same and is now called 'owner'.")
    else:
        print(f"Website password 'owner' (shown once, store it now): {password}")


def main():
    parser = argparse.ArgumentParser(prog="site-password.sh", description=__doc__.split(" Used")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the names")
    commands.add_parser("set", help="add a password or change it").add_argument("name")
    commands.add_parser("remove", help="switch a password off").add_argument("name")
    commands.add_parser("prepare").add_argument("caddy_settings")
    options = vars(parser.parse_args())
    actions = {
        "list": list_passwords,
        "set": set_password,
        "remove": remove_password,
        "prepare": prepare,
    }
    actions[options.pop("command")](**options)


if __name__ == "__main__":
    main()
