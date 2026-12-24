"""Synthetic, clearly labelled Rīgas ūdens report PDFs for tests and manual UI checks.

    python -m atlas.maps.context.water_arrears_fixture --out ../.runtime/water-arrears-fixture-pdfs

writes ``02.12.2026.pdf`` (reported debts) and ``02.12.2026_MP.pdf`` (repayment
balances). The addresses are invented, so none of them matches the real address
register; every amount is an obviously fake repeated digit, the heading says TESTA
DATI, and the import must use a ``.invalid`` source URL and ``--fixture``.
None of this is Rīgas ūdens data.
"""

import argparse
from pathlib import Path

FIXTURE_DATE = "02.12.2026"
FIXTURE_URL = f"https://fixture.invalid/testa-dati/{FIXTURE_DATE}.pdf"
FIXTURE_REPAYMENT_URL = f"https://fixture.invalid/testa-dati/{FIXTURE_DATE}_MP.pdf"
HEADING = "TESTA DATI - sintētisks pārskats, nav Rīgas ūdens dati (pēc stāvokļa 01.12.2026)"
# address, amount: exact match, korpuss, prospekts, key match (no postcode), a duplicate pair,
# an unmatched street, another place and a zero row.
DEBT_ROWS = (
    ("Testupes iela 14, Rīga, LV-1004", "111.11"),
    ("Maketa iela 10 k-1, Rīga, LV-1057", "222.22"),
    ("Paraugzemes prospekts 10, Rīga, LV-1067", "3 333.33"),
    ("Kārļa Valdemāriņa iela 77, Rīga", "444,44"),
    ("Izdomu iela 3, Rīga, LV-1016", "555.55"),
    ("Izdomu iela 3, Rīga, LV-1016", "666.66"),
    ("Testa iela 999, Rīga, LV-1001", "777.77"),
    ("Mazā Testrobežu iela 2, Ulbroka, Stopiņu pag., Ropažu nov., LV-2130", "888.88"),
    ("Testupes iela 20, Rīga, LV-1004", "0.00"),
)
REPAYMENT_ROWS = (("Testupes iela 14, Rīga, LV-1004", "99.99", "Kavē"),)

# Core-font glyph names for Latvian letters, mapped onto codes 128+ by a /Differences encoding.
_GLYPHS = {
    "Ā": "Amacron", "ā": "amacron", "Č": "Ccaron", "č": "ccaron", "Ē": "Emacron", "ē": "emacron",
    "Ģ": "Gcommaaccent", "ģ": "gcommaaccent", "Ī": "Imacron", "ī": "imacron", "Ķ": "Kcommaaccent",
    "ķ": "kcommaaccent", "Ļ": "Lcommaaccent", "ļ": "lcommaaccent", "Ņ": "Ncommaaccent",
    "ņ": "ncommaaccent", "Š": "Scaron", "š": "scaron", "Ū": "Umacron", "ū": "umacron",
    "Ž": "Zcaron", "ž": "zcaron",
}  # fmt: skip
_CODES = {char: 128 + index for index, char in enumerate(_GLYPHS)}


def _pdf_string(text):
    out = []
    for char in text:
        if char in _CODES:
            out.append(f"\\{_CODES[char]:03o}")
        elif " " <= char <= "~":
            out.append("\\" + char if char in "\\()" else char)
        else:
            raise ValueError(f"No glyph for {char!r} in the fixture font")
    return "(" + "".join(out) + ")"


def _content(lines):
    """Left text at x=40 and an optional amount column at x=430 (and a flag at x=500) per line."""
    ops = []
    for number, cells in enumerate(lines):
        y = 800 - 14 * number
        for x, text in zip((40, 430, 500), cells, strict=False):
            if text:
                ops.append(f"BT /F1 9 Tf 1 0 0 1 {x} {y} Tm {_pdf_string(text)} Tj ET")
    return "\n".join(ops).encode("latin-1")


def _objects(pages):
    differences = " ".join(f"/{name}" for name in _GLYPHS.values())
    font = f"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [128 {differences}] >> >>"
    page_ids = [4 + 2 * index for index in range(len(pages))]
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(f'{pid} 0 R' for pid in page_ids)}] /Count {len(pages)} >>".encode(),
        font.encode(),
    ]
    for page_id, lines in zip(page_ids, pages, strict=True):
        stream = _content(lines)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    return objects


def minimal_pdf(pages):
    """A valid PDF with Helvetica text; ``pages`` is a list of pages, each a list of line cells."""
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(_objects(pages), 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(offsets) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(offsets) + 1,
        xref,
    )
    return bytes(out)


def debt_pdf(rows=DEBT_ROWS, heading=HEADING, empty_page=False):
    pages = [[(heading,), ("Objekta nosaukums", "Parāds (EUR)"), *rows]]
    return minimal_pdf(pages + [[]] if empty_page else pages)


def repayment_pdf(rows=REPAYMENT_ROWS, heading=HEADING):
    return minimal_pdf([[(heading,), ("Objekta adrese", "Summa EUR", "Izpilde"), *rows]])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the synthetic water-arrears fixture PDFs.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{FIXTURE_DATE}.pdf").write_bytes(debt_pdf())
    (args.out / f"{FIXTURE_DATE}_MP.pdf").write_bytes(repayment_pdf())
    print(f"Wrote {args.out / f'{FIXTURE_DATE}.pdf'} and {args.out / f'{FIXTURE_DATE}_MP.pdf'}")


if __name__ == "__main__":
    main()
