"""Archive downloads stay on the fixed Common Crawl host (invariant audit REG-11).

Runs without the optional ``warcio`` dependency: ``download`` never touches it.
"""

import importlib
import importlib.util
import sys
import threading
import types
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError

import pytest


@pytest.fixture
def commoncrawl(monkeypatch):
    if importlib.util.find_spec('warcio') is None:
        for name in ('warcio', 'warcio.archiveiterator', 'warcio.exceptions'):
            stub = types.ModuleType(name)
            stub.ArchiveIterator, stub.ArchiveLoadFailed = object, Exception
            monkeypatch.setitem(sys.modules, name, stub)
        # Imported against the stubs only for this test; later imports load the real module again.
        sys.modules.pop('atlas.webpresence.commoncrawl', None)
        try:
            yield importlib.import_module('atlas.webpresence.commoncrawl')
        finally:
            sys.modules.pop('atlas.webpresence.commoncrawl', None)
        return
    yield importlib.import_module('atlas.webpresence.commoncrawl')


def serve(handler):
    server = HTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_a_redirect_from_the_archive_host_is_not_followed(commoncrawl, monkeypatch, tmp_path):
    requests = []

    class Elsewhere(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append('elsewhere')
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'not an archive')

        def log_message(self, *args):
            return None

    other = serve(Elsewhere)

    class Archive(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append('archive')
            self.send_response(302)
            self.send_header('Location', f'http://localhost:{other.server_port}/elsewhere')
            self.end_headers()

        def log_message(self, *args):
            return None

    archive = serve(Archive)
    monkeypatch.setattr(commoncrawl, 'DATA', f'http://127.0.0.1:{archive.server_port}/')
    try:
        with pytest.raises(HTTPError) as error:
            commoncrawl.download('crawl-data/CC-MAIN-2026-01/cc-index.paths.gz', tmp_path / 'x.gz')
    finally:
        archive.shutdown()
        other.shutdown()
    assert error.value.code == 302 and requests == ['archive']
    assert not (tmp_path / 'x.gz').exists()
