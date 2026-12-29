"""Password hashes: scrypt for new ones, bcrypt for the one that Caddy's basic_auth used before."""

import base64
import ctypes
import ctypes.util
import hashlib
import hmac
import os

# 64 MB of memory and about a tenth of a second for every guess.
_COST, _BLOCK, _ROUNDS = 2**16, 8, 2


def _scrypt(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=_COST, r=_BLOCK, p=_ROUNDS, maxmem=2**27, dklen=32
    )


def new_hash(password):
    salt = os.urandom(16)
    parts = (base64.b64encode(part).decode() for part in (salt, _scrypt(password, salt)))
    return "scrypt:" + ":".join(parts)


def _system_crypt(password, setting):
    """The operating system's own crypt(); Python no longer wraps it."""
    library = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.1")
    library.crypt.argtypes = (ctypes.c_char_p, ctypes.c_char_p)
    library.crypt.restype = ctypes.c_char_p
    # bcrypt reads 72 bytes at most and stops at a zero byte.
    return library.crypt(password.encode()[:72], setting.encode()) or b""


def matches(password, stored):
    """Whether this is the password behind a stored hash. Takes as long for a wrong one.

    Not for two threads at once: crypt() keeps its result in shared memory.
    """
    if "\0" in password:
        return False
    if stored.startswith("$2"):
        return hmac.compare_digest(_system_crypt(password, stored), stored.encode())
    _, salt, expected = stored.split(":")
    return hmac.compare_digest(
        _scrypt(password, base64.b64decode(salt)), base64.b64decode(expected)
    )
