import unittest
from update_location_symbols import catalogue_cards, image_extension, match_record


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


if __name__ == "__main__":
    unittest.main()
