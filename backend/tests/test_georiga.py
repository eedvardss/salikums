import json
import sqlite3
import struct
from urllib.parse import parse_qs, urlsplit

import pytest
from shapely.geometry import Point, Polygon

from atlas.maps.georiga import catalog, layers
from atlas.maps.georiga import import_layers as importer


def gpkg(path, table, rows, srid=3059, geometry_type="POINT"):
    """Minimal GeoPackage: one feature table with GP-header geometries."""
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER)"
    )
    db.execute(
        "INSERT INTO gpkg_geometry_columns VALUES (?, 'geom', ?, ?)", (table, geometry_type, srid)
    )
    keys = list(rows[0][0])
    db.execute(
        f'CREATE TABLE "{table}" (fid INTEGER PRIMARY KEY, geom BLOB, '
        + ", ".join(f'"{k}"' for k in keys)
        + ")"
    )
    for values, geometry in rows:
        blob = b"GP\x00\x01" + struct.pack("<i", srid) + geometry.wkb
        db.execute(
            f'INSERT INTO "{table}" (geom, {", ".join(chr(34) + k + chr(34) for k in keys)}) VALUES (?, {", ".join("?" for _ in keys)})',
            [blob, *[values.get(k) for k in keys]],
        )
    db.commit()
    db.close()
    return path.read_bytes()


def ckan(name, resources, licence="CC-BY-4.0", publisher="Rīgas dome"):
    return {
        "success": True,
        "result": {
            "name": name,
            "title": name,
            "license_id": licence,
            "organization": {"title": publisher},
            "resources": [
                {
                    "id": f"00000000-0000-0000-0000-{index:012d}",
                    "url": f"https://data.gov.lv/dati/dataset/11111111-1111-1111-1111-111111111111/resource/00000000-0000-0000-0000-{index:012d}/download/{filename}",
                    "format": "GPKG",
                    "name": filename,
                    "last_modified": "2026-09-27T09:00:00",
                }
                for index, filename in enumerate(resources)
            ],
        },
    }


class Fetcher:
    def __init__(self, packages, files):
        self.packages, self.files, self.calls = packages, files, []

    def __call__(self, url, limit=importer.MAX_BYTES):
        importer.validate_url(url)
        self.calls.append(url)
        parts = urlsplit(url)
        if parts.path.endswith("package_show"):
            return json.dumps(self.packages[parse_qs(parts.query)["id"][0]]).encode(), {}
        return self.files[parts.path.rsplit("/", 1)[-1]], {
            "last-modified": "Sun, 27 Sep 2026 09:00:00 GMT"
        }


def square(x, y, size=40):
    return Polygon([(x, y), (x + size, y), (x + size, y + size), (x, y + size)])


# ---------------------------------------------------------------- formatting


def test_designations_restore_only_the_lost_leading_zero():
    assert catalog.designation(1000711051, 11) == "01000711051"
    assert catalog.designation(10009308598002, 15) == "010009308598002"
    assert catalog.designation(1000059012.0) == "01000059012"
    assert catalog.designation("01000702109004", 14) == "01000702109004"
    # Text keeps its digits exactly; a wrong length is rejected, not padded.
    assert catalog.designation("1000711051", 11) is None
    assert catalog.designation(1000711051, 14) is None
    assert catalog.designation(1.5) is None


def test_latvian_number_date_and_link_formatting():
    assert catalog.number(1234567.891, 2, "m²") == "1 234 567,89 m²"
    assert catalog.number(1270.0, 2, "m²") == "1 270 m²"
    assert catalog.euro(61349) == "61 349 €"
    assert catalog.positive(0.0, 1, "kWh") is None
    assert catalog.day("2026-07-06 00:00:00.0000000") == "06.07.2026."
    assert catalog.day("31/12/2028") == "31.12.2028."
    assert catalog.day("2026-02-31") is None
    assert (
        catalog.official_link("https://www.rdpad.lv/plans.pdf") == "https://www.rdpad.lv/plans.pdf"
    )
    assert catalog.official_link("https://georiga.lv/vt_images/a.jpg") is None
    assert catalog.official_link("http://apkaimes.lv/x") is None


def test_deal_record_keeps_published_party_and_exact_object():
    row = {
        "kadastra_apzimejums": 1000990284,
        "tips": "Zemes vienība",
        "lig_veids": "Nomaksas pirkums",
        "lig_nr": "DI-26-1082-lī",
        "lig_tips": "Debitors",
        "ligumsledzejs": "Fiziska persona",
        "nosaukums": "Fiziska persona",
        "obj_platiba": 1270.0,
        "lig_speka_no": "2026-07-06 00:00:00.0000000",
    }
    record = catalog.municipal_deal(row, catalog.Resource("p", "f.gpkg", part="sale"), "t")
    facts = dict(record.facts)
    assert record.designations == ("01000990284",)
    assert facts["Līgumslēdzējs"] == "Fiziska persona"
    assert "Līgumslēdzēja reģ. Nr." not in facts
    assert facts["Pašvaldības uzskaitē"].startswith("Debitors")
    assert record.key == "sale:01000990284"


def test_noise_bands_and_unreported_energy_values():
    spec = catalog.Resource("p", "f.gpkg", part="2018:night")
    loud = catalog.noise({"db": "≥70"}, spec, "t")
    quiet = catalog.noise({"db": "40-44"}, spec, "t")
    assert loud.color == "#003994" and quiet.color == "#d6d6ff"
    assert loud.title == "≥70 dB(A)" and quiet.title == "40–44 dB(A)"
    renovated = catalog.renovated(
        {"cadastrename": "01000712059002", "paterins_pec_kwh": 0.0, "paterins_pirms_kwh": 149.82},
        catalog.Resource("p", "f.gpkg"),
        "t",
    )
    facts = dict(renovated.facts)
    assert "Patēriņš pēc renovācijas" not in facts
    assert facts["Patēriņš pirms renovācijas"] == "149,8 kWh/m² gadā"


def test_every_layer_has_resources_legend_or_data_legend_and_unique_kind():
    assert len(catalog.LAYERS) == len({layer.kind for layer in catalog.LAYERS.values()})
    for layer in catalog.LAYERS.values():
        assert layer.resources and layer.page
        assert layer.legend or layer.extra.get("legendFromData")


# ------------------------------------------------------------------ importer


@pytest.fixture
def trees(tmp_path):
    raw = gpkg(
        tmp_path / "trees.gpkg",
        "rigas_dizkoku_datubaze",
        [
            (
                {
                    "suga": "Ozols parastais",
                    "koka_nr": "2249",
                    "adrese": "Ščeparauga iela 6",
                    "kateg": 3,
                    "inform_zim": 1,
                },
                Point(506000, 311000),
            ),
            (
                {"suga": "Liepa", "koka_nr": "1", "adrese": None, "kateg": 4, "inform_zim": 0},
                Point(506300, 311300),
            ),
        ],
    )
    return Fetcher(
        {"rigas-dizkoku-datubaze": ckan("rigas-dizkoku-datubaze", ["rigas_dizkoku_datubaze.gpkg"])},
        {"rigas_dizkoku_datubaze.gpkg": raw},
    )


def test_import_publishes_versioned_snapshot_and_serves_records(tmp_path, trees):
    cache, root = tmp_path / "cache", tmp_path / "out"
    result = importer.import_layer("rigaTrees", cache, root, fetcher=trees)
    assert result["status"] == "published" and result["featureCount"] == 2
    state = importer.active("rigaTrees", root)
    assert state and (state["directory"] / "layer.sqlite").is_file()
    manifest = layers.layer_manifest("rigaTrees", root)
    assert manifest["available"] is True
    assert manifest["tiles"][0].startswith("/api/v1/map/georiga/vector/rigaTrees/")
    assert manifest["sources"][0]["sha256"] and manifest["licence"] == "CC-BY-4.0"
    lng, lat = importer.Transformer.from_crs(3059, 4326, always_xy=True).transform(506000, 311000)
    found = layers.inspect("rigaTrees", lng, lat, 16, root)
    assert [item["title"] for item in found["items"]] == ["Ozols parastais"]
    assert {"label": "Informatīvā zīme", "value": "Ir"} in found["items"][0]["facts"]
    # A second run with unchanged bytes keeps the snapshot and needs no download.
    calls = len(trees.calls)
    assert importer.import_layer("rigaTrees", cache, root, fetcher=trees)["status"] == "unchanged"
    assert trees.calls[calls:] == []


def test_licence_or_schema_change_keeps_previous_snapshot(tmp_path, trees):
    cache, root = tmp_path / "cache", tmp_path / "out"
    importer.import_layer("rigaTrees", cache, root, fetcher=trees)
    before = importer.active("rigaTrees", root)["token"]
    trees.packages["rigas-dizkoku-datubaze"]["result"]["license_id"] = "other"
    with pytest.raises(importer.SourceError, match="licence"):
        importer.import_layer("rigaTrees", tmp_path / "fresh-cache", root, fetcher=trees)
    trees.packages["rigas-dizkoku-datubaze"]["result"]["license_id"] = "CC-BY-4.0"
    trees.files["rigas_dizkoku_datubaze.gpkg"] = gpkg(
        tmp_path / "broken.gpkg",
        "rigas_dizkoku_datubaze",
        [({"suga": "Ozols"}, Point(506000, 311000))],
    )
    with pytest.raises(importer.SourceError, match="koka_nr"):
        importer.import_layer("rigaTrees", tmp_path / "other-cache", root, fetcher=trees)
    assert importer.active("rigaTrees", root)["token"] == before


def test_unexpected_urls_and_crs_are_rejected(tmp_path):
    with pytest.raises(importer.SourceError):
        importer.validate_url("https://example.com/dati/api/3/action/package_show")
    with pytest.raises(importer.SourceError):
        importer.validate_url("http://data.gov.lv/dati/api/3/action/package_show")
    raw = gpkg(tmp_path / "x.gpkg", "t", [({"suga": "x", "koka_nr": "1"}, Point(1, 1))], srid=3857)
    spec = catalog.Resource("p", "x.gpkg", required=("suga",))
    with pytest.raises(importer.SourceError, match="CRS"):
        list(importer.read_tables(raw, spec, importer.Counter()))


def test_property_facts_match_exact_designation_only(tmp_path):
    def land(name, code):
        return gpkg(
            tmp_path / name,
            name.removesuffix(".gpkg"),
            [
                (
                    {
                        "cadastre_designation": code,
                        "ownership_mark": "Pašvaldība",
                        "address": "Bez adreses",
                        "area": 160,
                    },
                    square(506000, 311000),
                )
            ],
            geometry_type="POLYGON",
        )

    files = {
        "rvp_piederosas_zemes.gpkg": land("rvp_piederosas_zemes.gpkg", "01000190022"),
        "rvp_piekritigas_zemes.gpkg": land("rvp_piekritigas_zemes.gpkg", "01000930608"),
        "rvp_daleji_piederosa_zeme.gpkg": land("rvp_daleji_piederosa_zeme.gpkg", "01000932309"),
    }
    fetcher = Fetcher(
        {"rigas-pasvaldibas-zemes": ckan("rigas-pasvaldibas-zemes", list(files))}, files
    )
    root = tmp_path / "out"
    importer.import_layer("rigaMunicipalLand", tmp_path / "cache", root, fetcher=fetcher)
    found = layers.property_facts("01000190022", root)
    assert found["available"] is True
    [group] = found["groups"]
    assert group["label"] == "Rīgas pašvaldības zeme"
    assert [item["title"] for item in group["items"]] == ["01000190022"]
    assert layers.property_facts("01000190023", root)["groups"] == []
    with pytest.raises(layers.HTTPException):
        layers.property_facts("0100019002", root)


def test_missing_snapshot_degrades_to_unavailable(tmp_path):
    assert layers.layer_manifest("rigaTrees", tmp_path)["available"] is False
    assert layers.inspect("rigaTrees", 24.1, 56.95, 15, tmp_path) == {
        "items": [],
        "limited": False,
        "available": False,
    }
    assert layers.property_facts("01000190022", tmp_path) == {
        "designation": "01000190022",
        "available": False,
        "groups": [],
    }
