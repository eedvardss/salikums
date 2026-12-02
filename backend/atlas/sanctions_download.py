"""Download and archive the raw sanctions-list files.

Downloads go only to a list's own HTTPS hosts (redirects included), are capped
at ``MAX_BYTES``, and the exact bytes are archived by SHA-256 under
``.runtime/sanctions-sources/``. data.gov.lv catalogue entries are checked for
the expected publisher and a CC0 licence before any resource is read.
"""

import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .crawler import USER_AGENT
from .sanctions_sources import SOURCES

RAW_ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "sanctions-sources"
MAX_BYTES = 96 * 1024 * 1024
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"


class _CheckedRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url(url, hosts):
    """ValueError unless the URL is plain HTTPS to one of ``hosts``."""
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.username
        or parsed.password
    ):
        raise ValueError(f"Unexpected sanctions source host: {parsed.hostname}")


def read_url(url, hosts, maximum=MAX_BYTES):
    """(body, Last-Modified header) of one allowed URL."""
    check_url(url, hosts)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with build_opener(_CheckedRedirect(hosts)).open(request, timeout=180) as response:
        modified = response.headers.get("Last-Modified")
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("Sanctions source exceeds size limit")
    return body, modified


def archive_raw(source, name, body, root=RAW_ROOT):
    """Keep the exact bytes; identical content is stored once. Returns (sha256, path)."""
    digest = hashlib.sha256(body).hexdigest()
    folder = Path(root) / source
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest[:16]}-{name}"
    if not path.exists():
        path.write_bytes(body)
    return digest, path


def ckan_resources(source, read):
    """The data.gov.lv package's resources, after checking its publisher and licence."""
    config = SOURCES[source]
    body, _ = read(CATALOG + urlencode({"id": config["package"]}), config["hosts"])
    envelope = json.loads(body)
    if envelope.get("success") is not True:
        raise ValueError(f"{source}: catalogue request failed")
    package = envelope["result"]
    if (package.get("organization") or {}).get("name") != config["organization"]:
        raise ValueError(f"{source}: unexpected publisher")
    if str(package.get("license_id", "")).lower() != "cc0-1.0":
        raise ValueError(f"{source}: licence changed; review required")
    return package["resources"]
