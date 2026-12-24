import hashlib
import importlib.util
import json
import ssl
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from update_location_symbols import (
    cached_districts,
    catalogue_cards,
    download_artwork,
    extract_pdf_artwork,
    fetch,
    image_extension,
    match_record,
)


def record(title, ref="1"):
    return {"title": title, "source_url": "https://example.test/" + ref}


class LocationSymbolsTest(unittest.TestCase):
    def test_city_parish_and_municipality_are_distinct(self):
        city = record("Mārupes pilsētas ģerbonis")
        parish = record("Mārupes pagasta ģerbonis")
        municipality = record("Mārupes novada ģerbonis")
        self.assertEqual(match_record("Mārupe", [city, parish, municipality], {}), city)
        self.assertEqual(match_record("Mārupes pag.", [city, parish, municipality], {}), parish)
        self.assertIsNone(match_record("Mārupe", [municipality], {}))

    def test_ambiguous_geography_never_gets_one_crest(self):
        self.assertIsNone(
            match_record(
                "Salas pag.",
                [record("Salas pagasta ģerbonis")],
                {"Salas pag.": ["031550", "039420"]},
            )
        )

    def test_duplicate_catalogue_versions_are_not_guessed(self):
        self.assertIsNone(
            match_record(
                "Mārupe",
                [
                    record("Mārupes pilsētas ģerbonis", "1"),
                    record("Mārupes pilsētas ģerbonis", "2"),
                ],
                {},
            )
        )

    def test_exact_typed_titles_and_inflection(self):
        for name, title in [
            ("Ventspils", "Ventspils pilsētas ģerbonis"),
            ("Baloži", "Baložu pilsētas ģerbonis"),
            ("Tukums", "Tukuma pilsētas ģerbonis"),
            ("Jūrmala", "Jūrmalas valstspilsētas  ģerbonis"),
        ]:
            with self.subTest(name=name):
                self.assertIsNotNone(match_record(name, [record(title)], {}))
        self.assertIsNone(match_record("Valka", [record("Valkas pilsētas teātra ģerbonis")], {}))

    def test_catalogue_parser_decodes_image_urls(self):
        cards = catalogue_cards(
            '<a href="/emblem/details/1439"><img alt="Mārupes pilsētas ģerbonis" src="/image.axd?fileId=1456&amp;maxWidth=150">'
        )
        self.assertEqual(len(cards), 1)
        self.assertIn("&maxWidth", cards[0]["image_url"])

    def test_error_pages_cannot_be_saved_as_images(self):
        with self.assertRaises(ValueError):
            image_extension(b"<html>Service unavailable</html>")

    def test_system_tls_fallback_keeps_certificate_verification(self):
        certificate_error = URLError(
            ssl.SSLCertVerificationError("Missing issuer in Python trust store")
        )
        with (
            patch("update_location_symbols.urlopen", side_effect=certificate_error),
            patch("update_location_symbols.shutil.which", return_value="/usr/bin/curl"),
            patch("update_location_symbols.subprocess.run") as run,
        ):
            run.return_value.stdout = b"verified official artwork"
            self.assertEqual(fetch("https://example.test/crest.png"), b"verified official artwork")
            command = run.call_args.args[0]
            self.assertNotIn("--insecure", command)
            self.assertNotIn("-k", command)
            self.assertEqual(command[-2:], ["--url", "https://example.test/crest.png"])

    def test_missing_images_fail_without_transport_fallback(self):
        missing = HTTPError("https://example.test/crest.png", 404, "Not found", {}, None)
        with (
            patch("update_location_symbols.urlopen", side_effect=missing),
            patch("update_location_symbols.subprocess.run") as run,
        ):
            with self.assertRaises(HTTPError):
                fetch("https://example.test/crest.png")
            run.assert_not_called()

    def test_cached_artwork_requires_exact_url_and_hash_and_preserves_age(self):
        payload = b"GIF89a official artwork"
        digest = hashlib.sha256(payload).hexdigest()
        filename = digest[:16] + ".gif"
        source = {"name": "Verified place", "image_url": "https://example.test/crest.gif"}
        cached = {**source, "file": filename, "sha256": digest}
        with (
            TemporaryDirectory() as directory,
            patch("update_location_symbols.fetch") as fetch_image,
        ):
            assets = Path(directory)
            (assets / filename).write_bytes(payload)
            self.assertEqual(
                download_artwork(source, {source["name"]: cached}, assets, "2026-09-29"),
                (payload, "2026-09-29"),
            )
            fetch_image.assert_not_called()
            (assets / filename).write_bytes(b"GIF89a different artwork")
            with self.assertRaisesRegex(ValueError, "integrity check"):
                download_artwork(source, {source["name"]: cached}, assets, "2026-09-29")
            fetch_image.assert_not_called()

    def test_verified_gif_originals_are_not_reencoded(self):
        self.assertEqual(image_extension(b"GIF87a official artwork"), "gif")
        self.assertEqual(image_extension(b"GIF89a official artwork"), "gif")

    def test_district_cache_requires_same_source_artwork_and_live_options(self):
        source = {
            "name": "City",
            "image_url": "https://example.test/crest.jpg",
            "districts_source": "https://example.test/districts",
        }
        names = [f"District {i}" for i in range(6)]
        symbol = "/location-symbols/original.jpg"
        cached = {
            "sources": [source],
            "places": {name: {"symbol": symbol, "label": "City · " + name} for name in names},
        }
        self.assertEqual(
            cached_districts(source, cached, names, symbol),
            [(name, "City · " + name) for name in names],
        )
        self.assertIsNone(
            cached_districts(
                {**source, "districts_source": "https://example.test/new"}, cached, names, symbol
            )
        )
        self.assertIsNone(
            cached_districts(
                {**source, "image_url": "https://example.test/new.jpg"}, cached, names, symbol
            )
        )
        self.assertIsNone(cached_districts(source, cached, names[:-1], symbol))
        self.assertIsNone(
            cached_districts(source, cached, names, "/location-symbols/different.jpg")
        )

    def test_incomplete_or_mislabelled_district_cache_is_not_reused(self):
        source = {
            "name": "City",
            "image_url": "https://example.test/crest.jpg",
            "districts_source": "https://example.test/districts",
        }
        names = [f"District {i}" for i in range(6)]
        symbol = "/location-symbols/original.jpg"
        cached = {
            "sources": [source],
            "places": {name: {"symbol": symbol, "label": "City · " + name} for name in names},
        }
        cached["places"][names[0]]["label"] = "City · Wrong district"
        self.assertIsNone(cached_districts(source, cached, names, symbol))
        del cached["places"][names[0]]
        self.assertIsNone(cached_districts(source, cached, names, symbol))

    def test_rauna_parish_is_not_the_former_municipality(self):
        parish = record("Raunas pagasta ģerbonis")
        municipality = record("Raunas novada ģerbonis")
        self.assertEqual(match_record("Raunas pag.", [municipality, parish], {}), parish)
        self.assertIsNone(match_record("Raunas pag.", [municipality], {}))


ROOT = Path(__file__).resolve().parents[1]
ARTWORK = ROOT / "apps/web/public/location-symbols"


class ImportedSymbolsTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "apps/web-shared/lib/location-symbols.json").read_text())
        self.sources = {source["file"]: source for source in self.manifest["sources"]}

    def test_permission_metadata_stays_consistent(self):
        for filename, source in self.sources.items():
            with self.subTest(filename=filename):
                self.assertEqual(Path(filename).stem, source["sha256"][:16])
                if source["public_use"]:
                    self.assertIn("terms_url", source)
                    self.assertNotIn(
                        source["usage_status"],
                        (
                            "unreviewed",
                            "unreviewed_historical_reference",
                            "municipal_permission_required_for_commercial_use",
                            "informative_use_scope_review_required",
                        ),
                    )
        for name, place in self.manifest["places"].items():
            with self.subTest(place=name):
                filename = place["symbol"].removeprefix("/location-symbols/")
                self.assertIn(filename, self.sources)
                self.assertEqual(place["public_use"], self.sources[filename]["public_use"])

    # Only a missing folder skips: one that is there but incomplete still fails.
    @unittest.skipUnless(
        ARTWORK.is_dir(),
        "The coats of arms are not in the repository; scripts/update_location_symbols.py downloads them",
    )
    def test_downloaded_artwork_matches_the_manifest(self):
        for filename, source in self.sources.items():
            with self.subTest(filename=filename):
                payload = (ARTWORK / filename).read_bytes()
                digest = hashlib.sha256(payload).hexdigest()
                self.assertEqual(digest, source["sha256"])
                self.assertEqual(filename, digest[:16] + "." + image_extension(payload))


@unittest.skipUnless(
    importlib.util.find_spec("pypdf"),
    "Install scripts/requirements-location-symbols.txt for PDF artwork tests",
)
class PdfArtworkTest(unittest.TestCase):
    def setUp(self):
        from pypdf import PdfWriter
        from pypdf.generic import (
            DecodedStreamObject,
            DictionaryObject,
            NameObject,
            NumberObject,
        )

        writer = PdfWriter()
        page = writer.add_blank_page(width=300, height=300)
        self.original = b"\xff\xd8 preserved JPEG stream \xff\xd9"
        image = DecodedStreamObject()
        image.set_data(self.original)
        image.update(
            {
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/Filter"): NameObject("/DCTDecode"),
                NameObject("/Width"): NumberObject(1),
                NameObject("/Height"): NumberObject(1),
                NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
                NameObject("/BitsPerComponent"): NumberObject(8),
            }
        )
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/XObject"): DictionaryObject(
                    {NameObject("/Reviewed"): writer._add_object(image)}
                ),
                NameObject("/Font"): DictionaryObject(
                    {NameObject("/F1"): writer._add_object(font)}
                ),
            }
        )
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 10 250 Td (Exact parish crest, 2001.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(content)
        output = BytesIO()
        writer.write(output)
        self.pdf = output.getvalue()
        self.selection = {
            "page": 1,
            "xobject": "/Reviewed",
            "caption": "Exact parish crest, 2001.",
            "document_sha256": hashlib.sha256(self.pdf).hexdigest(),
            "sha256": hashlib.sha256(self.original).hexdigest(),
        }

    def test_embedded_jpeg_is_preserved_byte_for_byte(self):
        self.assertEqual(extract_pdf_artwork(self.pdf, self.selection), self.original)

    def test_changed_document_page_caption_or_artwork_is_rejected(self):
        for change in [
            {"document_sha256": "0" * 64},
            {"page": 0},
            {"page": True},
            {"caption": "Different parish"},
            {"sha256": "0" * 64},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                extract_pdf_artwork(self.pdf, {**self.selection, **change})
        with self.assertRaises(KeyError):
            extract_pdf_artwork(self.pdf, {**self.selection, "xobject": "/Missing"})

    def test_cached_pdf_image_must_match_reviewed_artwork(self):
        different = b"\xff\xd8 different JPEG stream \xff\xd9"
        digest = hashlib.sha256(different).hexdigest()
        source = {
            "name": "Exact parish",
            "image_url": "https://example.test/source.pdf",
            "pdf_image": self.selection,
        }
        cached = {**source, "file": digest[:16] + ".jpg", "sha256": digest}
        with TemporaryDirectory() as directory:
            assets = Path(directory)
            (assets / cached["file"]).write_bytes(different)
            with self.assertRaisesRegex(ValueError, "differs from reviewed"):
                download_artwork(source, {source["name"]: cached}, assets, "2026-10-02")

    def test_changed_pdf_selection_does_not_reuse_previous_image(self):
        source = {
            "name": "Exact parish",
            "image_url": "https://example.test/source.pdf",
            "pdf_image": self.selection,
        }
        cached = {
            **source,
            "pdf_image": {**self.selection, "xobject": "/Old"},
            "file": "old.jpg",
            "sha256": "old",
        }
        with (
            TemporaryDirectory() as directory,
            patch("update_location_symbols.fetch", return_value=self.pdf) as fetch_pdf,
        ):
            original, retrieved = download_artwork(
                source, {source["name"]: cached}, Path(directory), "2020-01-01"
            )
            self.assertEqual(original, self.original)
            self.assertNotEqual(retrieved, "2020-01-01")
            fetch_pdf.assert_called_once_with(source["image_url"])


if __name__ == "__main__":
    unittest.main()
