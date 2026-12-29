"""Sessions: a signed cookie that says which password was used, on which host, and until when.

Nothing is stored on the server. A session ends when it expires, at logout in that browser, or for
everyone at once when its password is changed or removed.
"""

import hashlib
import hmac
import time

LIFETIME = 30 * 24 * 3600
# Browsers accept a __Host- cookie only over HTTPS and only from this exact host, so the other
# sites on the same domain can neither read nor replace it.
COOKIE = "__Host-salikums"
_ATTRIBUTES = "Path=/; Secure; HttpOnly; SameSite=Lax"


def _signature(password, host, expires):
    message = f"{host.lower()}\n{password.name}\n{expires}".encode()
    return hmac.new(bytes.fromhex(password.key), message, hashlib.sha256).hexdigest()


def new_token(password, host, now=None):
    expires = int(time.time() if now is None else now) + LIFETIME
    return f"{password.name}.{expires}.{_signature(password, host, expires)}"


def signed_in_as(token, passwords, host, now=None):
    """The name of the password behind a valid session, or None."""
    name, _, rest = token.partition(".")
    expires, _, signature = rest.partition(".")
    password = passwords.get(name)
    if not password or not (expires.isascii() and expires.isdigit()) or len(expires) > 12:
        return None
    if not hmac.compare_digest(signature.encode(), _signature(password, host, expires).encode()):
        return None
    return name if int(expires) > (time.time() if now is None else now) else None


def tokens_in(cookie_header):
    """Read by hand: Python's parser gives up when another site's cookie looks odd.

    All of them, so a false one planted by a site next door does not hide the real one.
    """
    pairs = (part.strip(" \t").partition("=") for part in cookie_header.split(";"))
    return [value for name, _, value in pairs if name == COOKIE]


def set_cookie(token):
    return f"{COOKIE}={token}; Max-Age={LIFETIME}; {_ATTRIBUTES}"


def clear_cookie():
    return f"{COOKIE}=; Max-Age=0; {_ATTRIBUTES}"
