import hashlib
import json
import ssl
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from update_location_symbols import catalogue_cards, download_artwork, fetch, image_extension, match_record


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
        self.assertIsNone(match_record("Salas pag.", [record("Salas pagasta ģerbonis")],
                                       {"Salas pag.": ["031550", "039420"]}))

    def test_duplicate_catalogue_versions_are_not_guessed(self):
        self.assertIsNone(match_record("Mārupe", [record("Mārupes pilsētas ģerbonis", "1"),
                                                   record("Mārupes pilsētas ģerbonis", "2")], {}))

    def test_exact_typed_titles_and_inflection(self):
        for name, title in [("Ventspils", "Ventspils pilsētas ģerbonis"),
                            ("Baloži", "Baložu pilsētas ģerbonis"),
                            ("Tukums", "Tukuma pilsētas ģerbonis"),
                            ("Jūrmala", "Jūrmalas valstspilsētas  ģerbonis")]:
            with self.subTest(name=name):
                self.assertIsNotNone(match_record(name, [record(title)], {}))
        self.assertIsNone(match_record("Valka", [record("Valkas pilsētas teātra ģerbonis")], {}))

    def test_catalogue_parser_decodes_image_urls(self):
        cards = catalogue_cards('<a href="/emblem/details/1439"><img alt="Mārupes pilsētas ģerbonis" src="/image.axd?fileId=1456&amp;maxWidth=150">')
        self.assertEqual(len(cards), 1)
        self.assertIn("&maxWidth", cards[0]["image_url"])

    def test_error_pages_cannot_be_saved_as_images(self):
        with self.assertRaises(ValueError):
            image_extension(b"<html>Service unavailable</html>")

    def test_system_tls_fallback_keeps_certificate_verification(self):
        certificate_error = URLError(ssl.SSLCertVerificationError("Missing issuer in Python trust store"))
        with patch("update_location_symbols.urlopen", side_effect=certificate_error), \
             patch("update_location_symbols.shutil.which", return_value="/usr/bin/curl"), \
             patch("update_location_symbols.subprocess.run") as run:
            run.return_value.stdout = b"verified official artwork"
            self.assertEqual(fetch("https://example.test/crest.png"), b"verified official artwork")
            command = run.call_args.args[0]
            self.assertNotIn("--insecure", command)
            self.assertNotIn("-k", command)
            self.assertEqual(command[-2:], ["--url", "https://example.test/crest.png"])

    def test_missing_images_fail_without_transport_fallback(self):
        missing = HTTPError("https://example.test/crest.png", 404, "Not found", {}, None)
        with patch("update_location_symbols.urlopen", side_effect=missing), \
             patch("update_location_symbols.subprocess.run") as run:
            with self.assertRaises(HTTPError):
                fetch("https://example.test/crest.png")
            run.assert_not_called()

    def test_cached_artwork_requires_exact_url_and_hash_and_preserves_age(self):
        payload = b"GIF89a official artwork"
        digest = hashlib.sha256(payload).hexdigest()
        filename = digest[:16] + ".gif"
        source = {"name": "Verified place", "image_url": "https://example.test/crest.gif"}
        cached = {**source, "file": filename, "sha256": digest}
        with TemporaryDirectory() as directory, patch("update_location_symbols.fetch") as fetch_image:
            assets = Path(directory)
            (assets / filename).write_bytes(payload)
            self.assertEqual(download_artwork(source, {source["name"]: cached}, assets, "2026-09-29"),
                             (payload, "2026-09-29"))
            fetch_image.assert_not_called()
            (assets / filename).write_bytes(b"GIF89a different artwork")
            with self.assertRaisesRegex(ValueError, "integrity check"):
                download_artwork(source, {source["name"]: cached}, assets, "2026-09-29")
            fetch_image.assert_not_called()

    def test_verified_gif_originals_are_not_reencoded(self):
        self.assertEqual(image_extension(b"GIF87a official artwork"), "gif")
        self.assertEqual(image_extension(b"GIF89a official artwork"), "gif")

    def test_rauna_parish_is_not_the_former_municipality(self):
        parish = record("Raunas pagasta ģerbonis")
        municipality = record("Raunas novada ģerbonis")
        self.assertEqual(match_record("Raunas pag.", [municipality, parish], {}), parish)
        self.assertIsNone(match_record("Raunas pag.", [municipality], {}))

    def test_imported_assets_and_permission_metadata_stay_consistent(self):
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / "apps/web/lib/location-symbols.json").read_text())
        sources = {source["file"]: source for source in manifest["sources"]}
        for filename, source in sources.items():
            with self.subTest(filename=filename):
                payload = (root / "apps/web/public/location-symbols" / filename).read_bytes()
                digest = hashlib.sha256(payload).hexdigest()
                self.assertEqual(digest, source["sha256"])
                self.assertEqual(filename, digest[:16] + "." + image_extension(payload))
                if source["public_use"]:
                    self.assertIn("terms_url", source)
                    self.assertNotIn(source["usage_status"], ("unreviewed", "municipal_permission_required_for_commercial_use", "informative_use_scope_review_required"))
        for name, place in manifest["places"].items():
            with self.subTest(place=name):
                filename = place["symbol"].removeprefix("/location-symbols/")
                self.assertIn(filename, sources)
                self.assertEqual(place["public_use"], sources[filename]["public_use"])


if __name__ == "__main__":
    unittest.main()
