"""The named passwords. One line each in a file only root can read: name, session key, hash."""

import re
import secrets
from dataclasses import dataclass

from . import hashes

NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
_KEY = re.compile(r"[0-9a-f]{64}")
_HASH = re.compile(
    r"\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}|scrypt:[A-Za-z0-9+/]{22}==:[A-Za-z0-9+/]{43}="
)
LONGEST = 200


@dataclass(frozen=True)
class Password:
    name: str
    # Signs this password's sessions. A new password gets a new key, which ends the old sessions.
    key: str
    hash: str


def with_new_key(name, stored_hash):
    return Password(name, secrets.token_hex(32), stored_hash)


def read_passwords(text):
    """{name: Password}. Anything unexpected is an error, so a damaged file lets nobody in."""
    passwords = {}
    for number, line in enumerate(text.splitlines(), start=1):
        parts = line.split(" ")
        patterns = (NAME, _KEY, _HASH)
        if len(parts) != len(patterns) or not all(map(re.fullmatch, patterns, parts)):
            raise ValueError(f"Line {number} of the password file is damaged.")
        if parts[0] in passwords:
            raise ValueError(f"Line {number} of the password file repeats a name.")
        passwords[parts[0]] = Password(*parts)
    return passwords


def write_passwords(passwords):
    return "".join(f"{p.name} {p.key} {p.hash}\n" for p in passwords.values())


def find_password(passwords, given):
    """The entry a visitor's password belongs to, or None. Always tries all of them."""
    if not given or len(given) > LONGEST:
        return None
    found = [p for p in passwords.values() if hashes.matches(given, p.hash)]
    return found[0] if found else None
