"""Where a visitor wanted to go, and where they may be sent."""

import re
from urllib.parse import quote, urlsplit

HOME = "/"
_LONGEST = 4000
# Everything a browser may send in an address, so nothing already encoded is encoded twice.
_KEEP = "/?#[]@!$&'()*+,;=:%~"
_NOT_IN_ADDRESSES = re.compile(r"[\x00-\x20\x7f\\]")
_OWN_PAGES = ("/login", "/logout")


def page_on_this_site(address):
    """The same address when it is a page of this very site, else the home page."""
    if len(address) > _LONGEST or _NOT_IN_ADDRESSES.search(address):
        return HOME
    if not address.startswith("/") or address.startswith("//"):
        return HOME
    if urlsplit(address).path.rstrip("/").lower() in _OWN_PAGES:
        return HOME
    return quote(address, safe=_KEEP)


def login_address(wanted):
    """The login page, remembering the page that was asked for."""
    page = page_on_this_site(wanted)
    return "/login" if page == HOME else f"/login?next={quote(page, safe='/')}"


def opens_a_page(path, headers):
    """Whether a person is opening a page, not a page fetching its data, pictures or map tiles."""
    destination = headers.get("Sec-Fetch-Dest")
    if destination:
        return destination == "document"
    # Link previews and old browsers do not say. Their addresses tell: files have a dot in the name.
    path = urlsplit(path).path
    return not path.startswith(("/api/", "/_next/")) and "." not in path.rsplit("/", 1)[-1]
