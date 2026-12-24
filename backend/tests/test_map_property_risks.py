from shapely.geometry import Point, box

from atlas.maps.realestate import risk_checks, risk_sampling, risks
from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import VectorStore

LNG, LAT = 24.1068, 56.9555
X, Y = risk_sampling.TO_MERCATOR(LNG, LAT)
LAT_SCALE = 0.5456  # cos(56.9555°): ground metres per EPSG:3857 metre


def parcel(size=40):
    return box(X - size, Y - size, X + size, Y + size)


def ctx(geometry=None, encumbrances=None, in_riga=True):
    return {
        "geometry": geometry or parcel(),
        "lat": LAT,
        "in_riga": in_riga,
        "encumbrance": lambda pick: None if encumbrances is None else pick(encumbrances),
        "encumbrance_date": "2026-09-26",
    }


def make_store(tmp_path, name, kinds, features):
    path = tmp_path / f"{name}.sqlite"
    publish_snapshot(path, {kind: {"geometryType": "Polygon"} for kind in kinds}, features)
    return VectorStore(path, kinds, f"/{name}")


def band(kind, low, high, geometry, source_id):
    return {
        "kind": kind,
        "source_id": source_id,
        "geometry": geometry,
        "properties": {"db_min": low, "db_max": high, "period_end": "2021-12-31T23:00:00Z"},
    }


def states(row):
    return {part["label"]: part["state"] for part in row["parts"]}


def noise_store(directory, features):
    kinds = ("noiseRiga", "noiseRigaNight", "noiseRail", "noiseAirport")
    return make_store(directory, "noise", kinds, features)


def test_noise_signal_uses_loudest_band_covering_enough_of_the_parcel(tmp_path, monkeypatch):
    around = box(X - 5000, Y - 5000, X + 5000, Y + 5000)
    corner = box(X + 38, Y + 38, X + 400, Y + 400)  # touches under 10 % of the parcel
    monkeypatch.setattr(
        risk_checks,
        "NOISE_STORE",
        noise_store(
            tmp_path,
            [
                band("noiseRiga", 50, 54, around, "a"),
                band("noiseRiga", 70, 74, corner, "b"),
                band("noiseRigaNight", 40, 44, around, "c"),
            ],
        ),
    )
    row = risk_checks.check_noise(ctx())
    assert row["state"] == "clear"
    assert states(row)["Rīgas aglomerācija (visi avoti)"] == "clear"
    assert row["parts"][0]["value"] == "Lden 50–54 dB · Lnight 40–44 dB"
    assert states(row)["Lidosta"] == "nodata"  # no airport contours within 15 km

    loud = box(X - 20, Y - 20, X + 400, Y + 400)  # covers a quarter of the parcel
    monkeypatch.setattr(
        risk_checks,
        "NOISE_STORE",
        noise_store(tmp_path / "loud", [band("noiseRiga", 55, 59, loud, "d")]),
    )
    row = risk_checks.check_noise(ctx())
    assert row["state"] == "signal"
    assert row["parts"][0]["value"] == "Lden 55–59 dB · Lnight zem 40 dB"


def test_noise_without_agglomeration_contours_is_not_covered(tmp_path, monkeypatch):
    far = box(X + 80000, Y, X + 90000, Y + 5000)
    monkeypatch.setattr(
        risk_checks, "NOISE_STORE", noise_store(tmp_path, [band("noiseRiga", 60, 64, far, "x")])
    )
    row = risk_checks.check_noise(ctx())
    assert states(row)["Rīgas aglomerācija (visi avoti)"] == "nodata"
    assert row["parts"][0]["value"] is None


def test_site_distance_is_ground_metres_with_fixed_signal_threshold(tmp_path, monkeypatch):
    def environment(offset_ground_m):
        point = Point(X + 40 + offset_ground_m / LAT_SCALE, Y)
        features = [
            {
                "kind": "pollutionHistorical",
                "source_id": "S1",
                "geometry": point,
                "properties": {"category": "x"},
            }
        ]
        kinds = ("pollutionHistorical", "degradedBuildings")
        return make_store(tmp_path / str(offset_ground_m), "environment", kinds, features)

    names = {"S1": {"title": "DUS Piemēru iela", "facts": [["Adrese", "Piemēru iela 31"]]}}
    monkeypatch.setattr(risk_checks, "_environment_names", lambda kind: (names, 0))
    monkeypatch.setattr(risk_checks, "ENVIRONMENT_STORE", environment(80))
    near = risk_checks.check_contamination(ctx())
    assert near["state"] == "signal"
    assert near["parts"][0]["value"] == "DUS Piemēru iela · 80 m"
    monkeypatch.setattr(risk_checks, "ENVIRONMENT_STORE", environment(400))
    mid = risk_checks.check_contamination(ctx())
    assert mid["state"] == "clear"
    assert "tuvākā: DUS Piemēru iela, 400 m" in mid["parts"][0]["value"]
    monkeypatch.setattr(risk_checks, "ENVIRONMENT_STORE", environment(5000))
    far = risk_checks.check_contamination(ctx())
    assert far["state"] == "clear" and far["parts"][0]["value"] == "nav konstatēts līdz 2 km"


def test_degraded_buildings_outside_riga_are_not_covered(tmp_path, monkeypatch):
    store = make_store(
        tmp_path,
        "environment",
        ("pollutionHistorical", "degradedBuildings"),
        [{"kind": "degradedBuildings", "source_id": "B", "geometry": parcel(), "properties": {}}],
    )
    monkeypatch.setattr(risk_checks, "ENVIRONMENT_STORE", store)
    monkeypatch.setattr(
        risk_checks, "_environment_names", lambda kind: ({"B": {"title": "Dzirnparauga 58"}}, 0)
    )
    assert risk_checks.check_degraded(ctx(in_riga=False))["state"] == "nodata"
    row = risk_checks.check_degraded(ctx(in_riga=True))
    assert row["state"] == "signal" and row["parts"][0]["value"] == "Dzirnparauga 58 · 0 m"


ENCUMBRANCES = [
    {"code": "7314010602", "name": "valsts nozīmes pilsētbūvniecības piemineklis"},
    {"code": "7314010700", "name": "kultūras piemineklis, kas atbilstoši UNESCO Konvencijai ..."},
    {
        "code": "7312010300",
        "name": "ekspluatācijas aizsargjoslas teritorija gar pašteces kanalizācijas vadu",
    },
]


def test_heritage_separates_monument_unesco_and_protection_zone():
    row = risk_checks.check_heritage(ctx(encumbrances=ENCUMBRANCES))
    assert row["state"] == "signal"
    assert states(row) == {
        "Kultūras piemineklis": "signal",
        "UNESCO pasaules mantojums": "signal",
        "Aizsardzības zona ap pieminekli": "clear",
    }
    assert row["parts"][0]["value"] == "Valsts nozīmes pilsētbūvniecības piemineklis"
    assert row["parts"][1]["value"] == "Iekļauts UNESCO pasaules mantojuma sarakstā"
    none = risk_checks.check_heritage(ctx(encumbrances=[ENCUMBRANCES[2]]))
    assert none["state"] == "clear"  # covered, nothing found
    assert risk_checks.check_heritage(ctx(encumbrances=None))["state"] == "unavailable"


def test_flood_reports_cadastral_ten_percent_and_modelled_one_percent(tmp_path, monkeypatch):
    water = box(X - 20, Y - 500, X + 500, Y + 500)  # about a third of the parcel
    stores = {
        kind: make_store(
            tmp_path / kind,
            kind,
            (kind,),
            [{"kind": kind, "source_id": "1", "geometry": water, "properties": {"probability": 1}}]
            if kind == "floodSpring"
            else [
                {
                    "kind": kind,
                    "source_id": "1",
                    "geometry": box(X + 9000, Y, X + 9100, Y + 100),
                    "properties": {},
                }
            ],
        )
        for kind in ("floodSea", "floodSpring", "floodIce")
    }
    monkeypatch.setattr(risk_checks, "FLOOD_STORES", stores)
    row = risk_checks.check_flood(
        ctx(encumbrances=[{"code": "7311020400", "name": "applūstošā teritorija"}])
    )
    assert row["state"] == "signal"
    parts = {part["label"]: part for part in row["parts"]}
    assert parts["Reizi 10 gados (10 %)"]["state"] == "signal"
    one = parts["Reizi 100 gados (1 %)"]
    assert one["state"] == "signal" and one["value"].startswith("pavasara plūdi ")
    assert "0,5" not in json_labels(row)  # the 0.5 % scenario is not imported, so it is not listed

    dry = risk_checks.check_flood(
        ctx(geometry=box(X - 900, Y + 2000, X - 800, Y + 2100), encumbrances=[])
    )
    assert states(dry)["Reizi 100 gados (1 %)"] == "clear"
    remote = risk_checks.check_flood(
        ctx(geometry=box(X + 90000, Y, X + 90100, Y + 100), encumbrances=[])
    )
    assert states(remote)["Reizi 100 gados (1 %)"] == "nodata"


def json_labels(row):
    return " ".join(part["label"] for part in row["parts"])


def test_row_state_prefers_signal_then_clear_then_nodata():
    part = lambda state: {"label": state, "state": state, "value": None, "date": None}
    assert risk_checks.risk_row("x", "X", [part("clear"), part("signal")], [])["state"] == "signal"
    assert risk_checks.risk_row("x", "X", [part("nodata"), part("clear")], [])["state"] == "clear"
    assert risk_checks.risk_row("x", "X", [part("nodata")], [])["state"] == "nodata"
    assert (
        risk_checks.risk_row("x", "X", [part("unavailable"), part("clear")], [])["state"] == "clear"
    )
    assert risk_checks.risk_row("x", "X", [part("unavailable")], [])["state"] == "unavailable"


def test_noise_share_counts_every_louder_band_not_one_polygon(tmp_path, monkeypatch):
    # Published END bands are separate rings: next to a road each 5 dB band covers
    # only 9 % of an 80 m parcel, yet 45 % of it is at or above 55 dB.
    rings = [
        band(
            "noiseRiga",
            low,
            high,
            box(X - 500, Y - 40 + i * 7.2, X + 500, Y - 40 + (i + 1) * 7.2),
            f"r{i}",
        )
        for i, (low, high) in enumerate([(75, None), (70, 74), (65, 69), (60, 64), (55, 59)])
    ]
    monkeypatch.setattr(risk_checks, "NOISE_STORE", noise_store(tmp_path, rings))
    row = risk_checks.check_noise(ctx())
    assert states(row)["Rīgas aglomerācija (visi avoti)"] == "signal"
    # 70 dB and louder cover 18 %; 75+ alone covers only 9 %.
    assert row["parts"][0]["value"].startswith("Lden 70–74 dB")


def test_flood_coverage_is_true_distance_not_bounding_box(tmp_path, monkeypatch):
    # One diagonal 40 km modelled reach; the parcel lies inside its bounding box but
    # about 14 km from the reach itself, outside the modelled territory.
    from shapely.geometry import Polygon

    reach = Polygon([(X, Y), (X + 40000, Y + 40000), (X + 40000, Y + 40100), (X, Y + 100)])
    stores = {
        kind: make_store(
            tmp_path / kind,
            kind,
            (kind,),
            [
                {
                    "kind": kind,
                    "source_id": "1",
                    "geometry": reach
                    if kind == "floodSpring"
                    else box(X - 90000, Y, X - 89900, Y + 100),
                    "properties": {},
                }
            ],
        )
        for kind in ("floodSea", "floodSpring", "floodIce")
    }
    monkeypatch.setattr(risk_checks, "FLOOD_STORES", stores)
    away = box(X + 38000 - 40, Y + 1000 - 40, X + 38000 + 40, Y + 1000 + 40)
    assert (
        states(risk_checks.check_flood(ctx(geometry=away, encumbrances=[])))[
            "Reizi 100 gados (1 %)"
        ]
        == "nodata"
    )
    near = box(X + 1000, Y + 1500, X + 1080, Y + 1580)  # about 270 m from the reach
    assert (
        states(risk_checks.check_flood(ctx(geometry=near, encumbrances=[])))[
            "Reizi 100 gados (1 %)"
        ]
        == "clear"
    )


def test_missing_layer_is_nodata_never_clear(tmp_path, monkeypatch):
    around = box(X - 5000, Y - 5000, X + 5000, Y + 5000)
    # Only the agglomeration day layer was imported: night, rail and airport are missing.
    store = make_store(
        tmp_path / "noise", "noise", ("noiseRiga",), [band("noiseRiga", 50, 54, around, "a")]
    )
    monkeypatch.setattr(risk_checks, "NOISE_STORE", store)
    assert set(states(risk_checks.check_noise(ctx())).values()) == {"nodata"}

    flood = make_store(tmp_path / "flood", "floodSea", ("floodSea",), [])
    monkeypatch.setattr(risk_checks, "FLOOD_STORES", {"floodSea": flood})
    assert (
        states(risk_checks.check_flood(ctx(encumbrances=[])))["Reizi 100 gados (1 %)"] == "nodata"
    )

    nature = make_store(tmp_path / "nature", "nature", ("notableTrees",), [])
    monkeypatch.setattr(risk_checks, "NATURE_STORE", nature)
    monkeypatch.setattr(risk_checks, "_ATTRIBUTES", tmp_path / "missing.json")
    row = risk_checks.check_nature(ctx(encumbrances=[]))
    assert states(row)["Aizsargājamās teritorijas (Natura 2000, mikroliegumi)"] == "nodata"

    environment = make_store(tmp_path / "environment", "environment", ("degradedBuildings",), [])
    monkeypatch.setattr(risk_checks, "ENVIRONMENT_STORE", environment)
    assert risk_checks.check_contamination(ctx())["state"] == "nodata"


def test_encumbrance_date_is_the_encumbrance_packets_own(monkeypatch):
    # Real ATVK 0033000 packets: parcel and valuation 2026-10-13, encumbrance 2026-10-12.
    monkeypatch.setattr(
        risks.cadastral_profile,
        "profile",
        lambda kind, ref: {
            "encumbrances": [],
            "unavailable": [],
            "sources": [
                {"preparedAt": "2026-10-13"},
                {"preparedAt": "2026-10-13"},
                {"preparedAt": "2026-10-12"},
            ],
        },
    )
    assert risks._Encumbrances("62010010003").date == "2026-10-12"
