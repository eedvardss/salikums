"""The login page of each design, read once at the start. Caddy itself serves the files it needs."""

import html
import re
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parent / "pages"
DESIGNS = ("original", "darbgalds")
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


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


def load_designs():
    return {name: Design((FOLDER / name / "login.html").read_text("utf-8")) for name in DESIGNS}
