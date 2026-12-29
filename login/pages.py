"""The login page of each design and the few files it needs, all read once at the start."""

import html
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parent / "pages"
DESIGNS = ("original", "darbgalds")
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
_TYPES = {".woff2": "font/woff2", ".js": "text/javascript; charset=utf-8"}


@dataclass(frozen=True)
class Message:
    """What went wrong, for the title of the page and for the line under the field."""

    title: str
    text: str


WRONG = Message("Nepareiza parole", "Parole nav pareiza. Mēģini vēlreiz.")
EMPTY = Message("Ievadi paroli", "Ievadi paroli, lai turpinātu.")
FAILED = Message("Mēģini vēlreiz", "Pieteikties neizdevās. Mēģini vēlreiz šajā lapā.")
TOO_MANY = Message("Pārāk daudz mēģinājumu", "Pārāk daudz mēģinājumu. Mēģini vēlreiz pēc minūtes.")


@dataclass(frozen=True)
class Design:
    template: str
    files: dict

    def page(self, site, next_page="/", message=None):
        """The page as HTML. `site` is this site's own address, for the link preview."""
        values = {
            "site": site,
            "next": next_page,
            "title": f"{message.title} · Salikums" if message else "Salikums · Latvijas dati",
            "message": message.text if message else "",
            "invalid": "true" if message else "false",
        }
        return _PLACEHOLDER.sub(lambda found: html.escape(values[found[1]]), self.template)


def _files_in(folder):
    return {
        path.name: (path.read_bytes(), _TYPES.get(path.suffix) or mimetypes.guess_type(path)[0])
        for path in folder.iterdir()
        if path.is_file() and path.suffix != ".html"
    }


def _load(name):
    template = (FOLDER / name / "login.html").read_text(encoding="utf-8")
    return Design(template, _files_in(FOLDER / "shared") | _files_in(FOLDER / name))


def load_designs():
    return {name: _load(name) for name in DESIGNS}
