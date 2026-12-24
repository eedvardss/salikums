"""Pure parts of the LNB time-machine catalogue builder.

Run: cd scripts && ../backend/.venv/bin/python -m unittest test_update_map_history_archives
"""

import json
import re
import unittest
from io import BytesIO
from urllib.error import HTTPError

from PIL import Image
from shapely.geometry import MultiPolygon, box

from update_map_history_archives import (
    blank_image,
    catalogue_records,
    clean_title,
    derive_name,
    derive_place,
    display_date,
    fold,
    footprint_facts,
    footprint_rings,
    genitive,
    map_noun,
    parse_geometry,
    qualifies,
    scale_denominator,
    scale_text,
    scan_resolution,
    shorten,
    sort_year,
    text,
    title_place,
    tms_size,
    usable_footprint,
    verify_wms,
    wgs84_bounds,
)

# PROJ fixture shared with apps/web-shared/tests/map-history.test.mjs.
RIGA = (507173.6299817345, 314275.29161192104)


def record(**fields):
    base = {
        "id": 1,
        "title": "Plan",
        "wms_url": "https://kartes.lndb.lv/app/services/1/ows/",
        "the_geom": "SRID=3059;POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))",
        "copyright": "Nav aizsargāts ar autortiesībām",
        "access_right": "Pieejams tīmeklī",
        "group": [],
    }
    return base | fields


def png(color, size=8):
    out = BytesIO()
    Image.new("RGBA", (size, size), color).save(out, "PNG")
    return out.getvalue()


def facts(**fields):
    return {"area_km2": 10, "covers_latvia": 0.001, "inside_latvia": 1} | fields


class RecordTextTest(unittest.TestCase):
    def test_rights_fields_may_be_strings_or_objects(self):
        self.assertEqual(text(" Pieejams tīmeklī "), "Pieejams tīmeklī")
        self.assertEqual(text({"name": "Nav pieejams"}), "Nav pieejams")
        self.assertEqual(text([{"title": "X"}]), "X")
        self.assertIsNone(text(None))
        self.assertIsNone(text(""))

    def test_only_unprotected_web_maps_qualify(self):
        self.assertEqual(qualifies(record()), (True, ""))
        protected = record(copyright="Ir aizsargāts ar autortiesībām")
        self.assertFalse(qualifies(protected)[0])
        self.assertFalse(qualifies(record(access_right="Nav pieejams"))[0])
        no_download = record(access_right="Pieejams tīmeklī (bez iespējas lejupielādēt)")
        self.assertFalse(qualifies(no_download)[0])
        self.assertFalse(qualifies(record(wms_url=None))[0])
        self.assertFalse(qualifies(record(the_geom=None))[0])
        nested = record(copyright={"name": "Nav aizsargāts ar autortiesībām"})
        self.assertTrue(qualifies(nested)[0])

    def test_dates_keep_catalogue_uncertainty_and_sort_by_first_year(self):
        self.assertEqual(
            display_date(record(date_created="[1880-1883]", date_issued="[1883]")), "[1880-1883]"
        )
        self.assertEqual(display_date(record(date_created=None, date_issued="1885")), "1885")
        self.assertEqual(sort_year("[187-]"), 1870)
        self.assertEqual(sort_year("[ap 1720]"), 1720)
        self.assertEqual(sort_year("1792/3"), 1792)
        self.assertIsNone(sort_year(None))
        self.assertIsNone(sort_year("[s.a.]"))

    def test_scale_comes_from_the_statement_or_the_title(self):
        self.assertEqual(scale_text(record(scale=["[aptuveni 1:13,200]"])), "[aptuveni 1:13,200]")
        self.assertEqual(scale_text(record(title="Latvia 1:50,000")), "1:50,000")
        self.assertEqual(
            scale_text(record(title="Karte von Russland 1:126 000 : Gruppe Vb")), "1:126 000"
        )
        self.assertIsNone(scale_text(record(title="Rīgas plāns", scale=["Mērogs nav norādīts"])))
        self.assertEqual(scale_denominator("Mērogs aptuveni 1:593 000"), 593000)
        self.assertEqual(scale_denominator("[1:2,100]"), 2100)
        self.assertIsNone(scale_denominator(None))


class GeometryTest(unittest.TestCase):
    def test_bounds_are_converted_from_lks92(self):
        x, y = RIGA
        geometry = parse_geometry(
            f"SRID=3059;MULTIPOLYGON ((({x - 1} {y - 1}, {x + 1} {y - 1}, "
            f"{x + 1} {y + 1}, {x - 1} {y + 1}, {x - 1} {y - 1})))"
        )
        west, south, east, north = wgs84_bounds(geometry)
        self.assertAlmostEqual((west + east) / 2, 24.118, places=6)
        self.assertAlmostEqual((south + north) / 2, 56.972, places=6)
        self.assertLess(west, east)

    def test_self_intersecting_footprints_are_repaired(self):
        bow = parse_geometry(
            "SRID=3059;POLYGON ((500000 300000, 501000 301000, 501000 300000, 500000 301000, 500000 300000))"
        )
        self.assertTrue(bow.is_valid)
        self.assertGreater(bow.area, 0)

    def test_footprints_outside_latvia_or_continental_are_rejected(self):
        riga = box(RIGA[0] - 500, RIGA[1] - 500, RIGA[0] + 500, RIGA[1] + 500)
        facts_riga = footprint_facts(riga)
        self.assertAlmostEqual(facts_riga["area_km2"], 1)
        self.assertEqual(facts_riga["inside_latvia"], 1)
        self.assertTrue(usable_footprint(facts_riga)[0])
        far = footprint_facts(box(-2e6, -2e6, -1.99e6, -1.99e6))
        self.assertEqual(usable_footprint(far), (False, "ģeoreference ārpus Latvijas"))
        huge = footprint_facts(box(-1e6, -1e6, 2e6, 2e6))
        self.assertFalse(usable_footprint(huge)[0])
        self.assertIn("pārāk liels", usable_footprint(huge)[1])

    def test_footprint_rings_only_for_sheet_series_with_gaps(self):
        x, y = RIGA
        whole = box(x, y, x + 10000, y + 10000)
        self.assertIsNone(footprint_rings(whole))
        sheets = MultiPolygon(
            [box(x, y, x + 10000, y + 10000), box(x + 30000, y + 30000, x + 40000, y + 40000)]
        )
        rings = footprint_rings(sheets)
        self.assertEqual(len(rings), 2)
        for ring in rings:
            self.assertEqual(ring[0], ring[-1])
            self.assertTrue(all(20 < lon < 29 and 55 < lat < 59 for lon, lat in ring))

    def test_scan_resolution_spreads_the_footprint_over_scanned_pixels(self):
        self.assertAlmostEqual(scan_resolution(4_676_000, [(9619, 7822)]), 0.249, places=3)
        # An unknown sheet counts as the average known sheet.
        self.assertEqual(
            scan_resolution(4e6, [(1000, 1000), None]), scan_resolution(4e6, [(1000, 1000)] * 2)
        )
        self.assertIsNone(scan_resolution(4e6, [None]))
        self.assertIsNone(scan_resolution(0, [(10, 10)]))

    def test_tms_pixel_size(self):
        xml = '<TileMap><BoundingBox minx="0.0" miny="-7822.0" maxx="9619.0" maxy="0.0"/></TileMap>'
        self.assertEqual(tms_size(xml), (9619, 7822))
        self.assertIsNone(tms_size("<html>Server Error (500)</html>"))


class PlaceAndNameTest(unittest.TestCase):
    known = (
        "Jelgava",
        "Kurzeme un Zemgale",
        "Latvija",
        "Liepāja",
        "Rīga",
        "Valka un Valga",
        "Vidzeme",
    )

    def place(self, rec, **extra):
        return derive_place(rec, facts(**extra), self.known, {"Valka un Valga": [(616000, 410000)]})

    def test_fold_handles_latvian_and_cyrillic(self):
        self.assertEqual(fold("Rīga"), "riga")
        self.assertEqual(fold("Рига"), "riga")
        self.assertEqual(fold("Латвии"), "latvii")

    def test_lnb_groups_name_the_place(self):
        self.assertEqual(self.place(record(group=["Rīga", "Tūrisma kartes"])), ("Rīga", "named"))
        self.assertEqual(
            self.place(record(group=["Senās kartes", "Vidzeme"])), ("Vidzeme", "named")
        )
        self.assertEqual(self.place(record(group=["Valka un Valga"])), ("Valka un Valga", "named"))

    def test_country_scale_maps_are_latvia_or_the_wider_area(self):
        groups = ["Baltija un visa Latvija", "Kurzeme un Zemgale", "Vidzeme"]
        self.assertEqual(
            self.place(record(group=groups), covers_latvia=0.9, inside_latvia=0.9),
            ("Latvija", "named"),
        )
        wide = record(group=["Eiropa", "Baltija un visa Latvija"])
        self.assertEqual(self.place(wide, covers_latvia=1, inside_latvia=0.2), ("Eiropa", "named"))

    def test_title_names_a_known_place_in_any_language(self):
        self.assertEqual(title_place("Wegekarte des Rigaschen Kreises", self.known), "Rīga")
        self.assertEqual(
            title_place("[Топографическая карта Латвии 1:21,000]", self.known), "Latvija"
        )
        self.assertEqual(title_place("[Liepāja - Alsunga - Skrunda]", self.known), "Liepāja")
        self.assertIsNone(title_place("Der Wendensche Kreis", self.known))

    def test_unnamed_local_maps_take_the_nearest_town_else_part_of_latvia(self):
        near = record(title="Ērģemes pilsnovads", the_geom="x")
        self.assertEqual(
            self.place(near, area_km2=2000, centre=(620000, 412000)), ("Valka un Valga", "vicinity")
        )
        far = record(title="Der Wendensche Kreis")
        self.assertEqual(
            self.place(far, area_km2=20000, centre=(570000, 340000)), ("Latvija", "part")
        )
        named = record(title="Daugava", geographic_name=["Daugava, upe"])
        self.assertEqual(self.place(named), ("Daugava", "named"))

    def test_place_precedence_and_fallbacks(self):
        # Several regions name no single place: the title decides.
        regions = record(title="Plan der Stadt Riga", group=["Vidzeme", "Latgale"])
        self.assertEqual(self.place(regions), ("Rīga", "named"))
        # A country-scale map mostly outside Latvia without a wide-area group is still Latvija.
        self.assertEqual(
            self.place(record(), covers_latvia=0.6, inside_latvia=0.1), ("Latvija", "named")
        )
        # Country scale wins over a title naming a town.
        self.assertEqual(
            self.place(regions, covers_latvia=0.5, inside_latvia=0.5), ("Latvija", "named")
        )
        # Geographic names skip empty qualifiers; the title wins over them.
        geo = record(title="Karte", geographic_name=["(upe)", "Gauja (upe)"])
        self.assertEqual(self.place(geo), ("Gauja", "named"))
        self.assertEqual(self.place({**geo, "title": "Jelgavas plāns"}), ("Jelgava", "named"))
        # Vicinity needs a small footprint, a centre and a town within reach.
        unnamed = record(title="Karte")
        close = {"area_km2": 5000, "centre": (620000, 412000)}
        self.assertEqual(self.place(unnamed, **close), ("Valka un Valga", "vicinity"))
        self.assertEqual(self.place(unnamed, **{**close, "area_km2": 5001}), ("Latvija", "part"))
        self.assertEqual(self.place(unnamed, area_km2=10), ("Latvija", "part"))
        self.assertEqual(
            self.place(unnamed, area_km2=10, centre=(500000, 300000)), ("Latvija", "part")
        )

    def test_genitive(self):
        cases = {
            "Rīga": "Rīgas",
            "Dobele": "Dobeles",
            "Cēsis": "Cēsu",
            "Balvi": "Balvu",
            "Strenči": "Strenču",
            "Tukums": "Tukuma",
            "Daugavpils": "Daugavpils",
            "Saldus": "Saldus",
            "Kurzeme un Zemgale": "Kurzemes un Zemgales",
            "Krievijas impērija": "Krievijas impērijas",
        }
        for place, expected in cases.items():
            self.assertEqual(genitive(place), expected)

    def test_latvian_titles_are_cleaned_and_shortened(self):
        self.assertEqual(
            clean_title("[Rīgas pilsētas gruntsgabalu plāns]"), "Rīgas pilsētas gruntsgabalu plāns"
        )
        self.assertEqual(clean_title("Vidzemes speciālkarte : 4. lapa"), "Vidzemes speciālkarte")
        self.assertEqual(clean_title("Gaujas poligons [Ādažu pagasts]"), "Gaujas poligons")
        self.assertEqual(
            clean_title("Latvijas karte (Kurzeme līdz ar Vidzemes daļu)"), "Latvijas karte"
        )
        self.assertEqual(clean_title("[Liepāja - Alsunga - Skrunda]"), "Liepāja–Alsunga–Skrunda")
        long = shorten(
            "Vidzemes un Kurzemes speciālkarte pēc pašiem pilnīgākiem jaunākiem izdevumiem"
        )
        self.assertLessEqual(len(long), 44)
        self.assertTrue(long.endswith("…"))
        self.assertFalse(re.search(r"\s…$", long))

    def test_foreign_titles_become_place_and_map_type(self):
        self.assertEqual(map_noun(record(title="Огре : план-схема")), "shematiskais plāns")
        self.assertEqual(map_noun(record(title="Вентспилс : (O-34-92)")), "topogrāfiskā karte")
        self.assertEqual(map_noun(record(title="Plan von Doblen")), "plāns")
        self.assertEqual(
            map_noun(record(title="Карта", group=["Dzelzceļu kartes"])), "dzelzceļu karte"
        )
        self.assertEqual(
            map_noun(record(title="Karte", group=["Vācijas armija (1894-1945)"])), "militārā karte"
        )
        self.assertEqual(
            derive_name(record(title="Огре : план-схема"), "Ogre"), "Ogres shematiskais plāns"
        )
        self.assertEqual(
            derive_name(record(title="Cēsu pilsētas plāns"), "Cēsis"), "Cēsu pilsētas plāns"
        )
        self.assertEqual(
            derive_name(
                record(title="O-35-89-B-23 Gaujiena : Ostland 1:10 000"), "Ape", "vicinity"
            ),
            "Apes apkārtnes topogrāfiskā karte",
        )
        self.assertEqual(
            derive_name(record(title="Wegekarte", group=["Ceļu kartes"]), "Latvija", "part"),
            "Ceļu karte (Latvijas daļa)",
        )


class NetworkLogicTest(unittest.TestCase):
    def test_broken_catalogue_records_are_skipped_one_by_one(self):
        broken = {13}
        calls = []

        def fetch(url):
            offset = int(re.search(r"offset=(\d+)", url).group(1))
            limit = int(re.search(r"limit=(\d+)", url).group(1))
            calls.append((offset, limit))
            ids = [i for i in range(offset, offset + limit) if i < 25]
            if broken & set(ids):
                raise HTTPError(url, 500, "Internal Server Error", None, BytesIO())
            return json.dumps(
                {"count": 25, "results": [{"id": i} for i in ids]}
            ).encode(), "application/json"

        records, skipped = catalogue_records(fetch, total=25, log=lambda _: None)
        self.assertEqual(skipped, [13])
        self.assertEqual(sorted(r["id"] for r in records), [i for i in range(25) if i != 13])
        self.assertLess(len(calls), 25)

    def test_blank_images_are_detected(self):
        self.assertTrue(blank_image(png((0, 0, 0, 0))))
        self.assertTrue(blank_image(png((255, 255, 255, 255))))
        image = Image.new("RGBA", (8, 8), (255, 255, 255, 255))
        image.putpixel((3, 3), (20, 30, 40, 255))
        out = BytesIO()
        image.save(out, "PNG")
        self.assertFalse(blank_image(out.getvalue()))
        self.assertIsNone(blank_image(b"<ServiceException/>"))

    def test_wms_check_tries_other_points_before_failing(self):
        x, y = RIGA
        geometry = MultiPolygon(
            [box(x, y, x + 2000, y + 2000), box(x + 5000, y, x + 6000, y + 1000)]
        )
        content = Image.new("RGBA", (8, 8), (255, 255, 255, 255))
        content.putpixel((1, 1), (0, 0, 0, 255))
        out = BytesIO()
        content.save(out, "PNG")
        answers = iter([(png((0, 0, 0, 0)), "image/png"), (out.getvalue(), "image/png; mode=8bit")])

        def fetch(url, cached=True):
            self.assertFalse(cached)
            self.assertIn("LAYERS=7", url)
            return next(answers)

        result = verify_wms(fetch, "7", "https://example.test/ows/", geometry)
        self.assertEqual(
            result, {"ok": True, "imageBytes": len(out.getvalue()), "imageType": "image/png"}
        )

        def failing(url, cached=True):
            return b"<html/>", "text/html"

        self.assertEqual(
            verify_wms(failing, "7", "https://example.test/ows/", geometry)["ok"], False
        )


if __name__ == "__main__":
    unittest.main()
