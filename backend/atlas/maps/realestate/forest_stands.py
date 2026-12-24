"""Per-parcel forest detail from the VMD forest register (CC0).

Stand attributes come from ``atlas.maps.realestate.import_forest_stands``. Volume is NOT a
register field: it is derived here as basal area x height x form factor, and
always labelled as an estimate. Felling readiness compares the dominant
species' age with the minimum main-felling age of the Forest Law.
"""

import json
import re
from collections import defaultdict
from contextlib import contextmanager
from datetime import date

from fastapi import APIRouter, HTTPException

from ..cache import READ_ONLY
from ..vector.import_forest import LAND_CATEGORIES
from .import_forest_stands import PATH

router = APIRouter(prefix="/api/v1/map/forest-stands", tags=["map"])
FOREST_CATEGORY = "10"
MAX_STANDS = 200
SPECIES = {
    "1": "Priede",
    "3": "Egle",
    "4": "Bērzs",
    "6": "Melnalksnis",
    "8": "Apse",
    "9": "Baltalksnis",
    "10": "Ozols",
    "11": "Osis",
    "12": "Liepa",
    "13": "Lapegle",
    "14": "Citas priedes",
    "15": "Citas egles",
    "16": "Goba, vīksna",
    "17": "Dižskabārdis",
    "18": "Skabārdis",
    "19": "Papele",
    "20": "Vītols",
    "21": "Blīgzna",
    "22": "Ciedru priede",
    "23": "Baltegle",
    "24": "Kļava",
    "25": "Saldais ķirsis",
    "26": "Mežābele",
    "27": "Bumbiere",
    "28": "Duglāzija",
    "29": "Īve",
    "32": "Pīlādzis",
    "35": "Ieva",
    "50": "Dzeltenā akācija",
    "61": "Ozols",
    "62": "Liepa",
    "63": "Kļava",
    "64": "Osis",
    "65": "Goba, vīksna",
    "66": "Riekstkoks",
    "67": "Zirgkastanis",
    "68": "Hibrīdā apse",
    "69": "Robīnija",
}  # VMD classifier "S" (species), also merging the "citas ..." codes under one name
# Meža likums 9. panta pirmās daļas 1. punkts: minimum main-felling age in years by
# dominant species, as (best, poorest) site class. The register publishes no site class.
_PINE, _SPRUCE = (101, 121), (81, 81)
FELLING_AGE = {
    "10": (101, 121),
    "61": (101, 121),
    "1": _PINE,
    "13": _PINE,
    "14": _PINE,
    "22": _PINE,
    "3": _SPRUCE,
    "15": _SPRUCE,
    "11": _SPRUCE,
    "64": _SPRUCE,
    "12": _SPRUCE,
    "62": _SPRUCE,
    "16": _SPRUCE,
    "65": _SPRUCE,
    "24": _SPRUCE,
    "63": _SPRUCE,
    "4": (71, 51),
    "6": (71, 71),
    "8": (41, 41),
}
# Breast-height form factor f by mean height 11..29 m (MK noteikumi Nr. 370, 2000, 1. pielikums;
# repealed 2003 and used here only to estimate volume). Other species use the birch column.
_FORM = {
    "pine": (
        0.5583,
        0.5449,
        0.5351,
        0.5245,
        0.5128,
        0.5042,
        0.4964,
        0.4893,
        0.4808,
        0.4748,
        0.4692,
        0.4659,
        0.4611,
        0.4585,
        0.4561,
        0.4539,
        0.4501,
        0.4483,
        0.4449,
    ),
    "spruce": (
        0.5951,
        0.5873,
        0.5682,
        0.5624,
        0.5511,
        0.5466,
        0.5367,
        0.5273,
        0.5184,
        0.5100,
        0.5020,
        0.4889,
        0.4763,
        0.4747,
        0.4733,
        0.4668,
        0.4657,
        0.4646,
        0.4638,
    ),
    "birch": (
        0.5028,
        0.4934,
        0.4855,
        0.4787,
        0.4730,
        0.4680,
        0.4637,
        0.4601,
        0.4569,
        0.4543,
        0.4520,
        0.4501,
        0.4485,
        0.4472,
        0.4462,
        0.4453,
        0.4447,
        0.4443,
        0.4440,
    ),
}
_FORM_GROUP = {
    **dict.fromkeys(("1", "13", "14", "22"), "pine"),
    **dict.fromkeys(("3", "15", "23"), "spruce"),
}
AGE_CLASSES = (
    (0, 20, "līdz 20"),
    (21, 40, "21–40"),
    (41, 60, "41–60"),
    (61, 80, "61–80"),
    (81, 100, "81–100"),
    (101, 999, "virs 100"),
)
RESTRICTIONS = {
    "1": "Aizliegta mežsaimnieciskā darbība",
    "2": "Aizliegta galvenā cirte un kopšanas cirte",
    "3": "Aizliegta galvenā cirte",
    "4": "Aizliegta kailcirte",
    "5": "Sezonāli aizliegta mežsaimnieciskā darbība",
}
ORIGIN = {"1": "Dabiska", "2": "Sēta vai stādīta"}
SOURCE = {
    "name": "VMD · Meža valsts reģistrs",
    "url": "https://data.gov.lv/dati/dataset/meza-valsts-registra-meza-dati",
    "licence": "CC0-1.0",
    "law": {
        "name": "Meža likums, 9. panta pirmās daļas 1. punkts",
        "url": "https://likumi.lv/ta/id/2825-mezu-likums",
    },
    "regulation": {
        "name": 'MK noteikumi Nr. 935 "Noteikumi par koku ciršanu mežā"',
        "url": "https://likumi.lv/ta/id/253760",
    },
}


def form_factor(code, height):
    column = _FORM[_FORM_GROUP.get(code, "birch")]
    return column[min(max(round(height), 11), 29) - 11]


def stand_volume(trees):
    """Estimated m3/ha of the first storey: sum of basal area x height x form factor."""
    return sum(
        g * h * form_factor(code, h) for code, _age, h, _d, g, _n in trees if g > 0 and h > 0
    )


def felling(code, age):
    """('reached' | 'depends' | 'not' | None, (lowest, highest) minimum age)."""
    limits = FELLING_AGE.get(code)
    if limits is None or age <= 0:
        return None, None
    low, high = sorted(limits)
    return ("reached" if age >= high else "depends" if age >= low else "not"), (
        low,
        high,
    )


def describe(row, today):
    (
        objectid,
        block,
        stand,
        area,
        forest,
        category,
        origin,
        year,
        restriction,
        plantation,
        raw,
    ) = row
    trees = [t for t in json.loads(raw) if t[0] in SPECIES]
    basal = sum(t[4] for t in trees)
    result = {
        "id": objectid,
        "block": block,
        "stand": stand,
        "areaHa": area,
        "forestHa": forest,
        "category": LAND_CATEGORIES.get(category, category),
        "isStand": category == FOREST_CATEGORY and bool(trees),
        "origin": ORIGIN.get(origin),
        "inventoryYear": year,
        "restriction": RESTRICTIONS.get(restriction),
        "plantation": bool(plantation),
    }
    if not result["isStand"]:
        return result
    species = [
        {
            "code": code,
            "name": SPECIES[code],
            "age": age,
            "height": height,
            "diameter": diameter,
            "basalArea": g,
            "share": g / basal if basal else None,
        }
        for code, age, height, diameter, g, _n in sorted(trees, key=lambda t: -t[4])
    ]
    main = species[0]
    elapsed = max(0, today.year - year) if year else 0
    age_now = main["age"] + elapsed if main["age"] else 0
    status, limits = felling(main["code"], age_now)
    per_ha = stand_volume(trees)
    return {
        **result,
        "species": species,
        "mainSpecies": main["name"],
        "ageNow": age_now,
        "m3PerHa": per_ha,
        "m3Total": per_ha * (forest or 0),
        "fellingStatus": status,
        "fellingAge": {"from": limits[0], "to": limits[1]} if limits else None,
        "_volume": {
            t[0]: t[4] * t[2] * form_factor(t[0], t[2]) * (forest or 0) for t in trees if t[4] > 0
        },
    }


def summarise(stands):
    forest = [s for s in stands if s["isStand"]]
    stock = defaultdict(float)
    ages = {label: 0.0 for *_, label in AGE_CLASSES}
    ready = depends = 0.0
    for s in forest:
        for code, volume in s.pop("_volume").items():
            stock[SPECIES[code]] += volume
        for low, high, label in AGE_CLASSES:
            if low <= s["ageNow"] <= high:
                ages[label] += s["forestHa"] or 0
                break
        ready += (s["forestHa"] or 0) if s["fellingStatus"] == "reached" else 0
        depends += (s["forestHa"] or 0) if s["fellingStatus"] == "depends" else 0
    total = sum(stock.values())
    others = defaultdict(float)
    for s in stands:
        if not s["isStand"]:
            others[s["category"]] += s["areaHa"] or 0
    return {
        "standCount": len(forest),
        "areaHa": sum(s["areaHa"] or 0 for s in stands),
        "forestHa": sum(s["forestHa"] or 0 for s in forest),
        "m3Total": sum(s["m3Total"] for s in forest),
        "species": [
            {"name": name, "share": volume / total}
            for name, volume in sorted(stock.items(), key=lambda item: -item[1])
        ]
        if total
        else [],
        "ageClasses": [{"label": label, "ha": ha} for label, ha in ages.items()],
        "readyHa": ready,
        "dependsHa": depends,
        "otherLand": [
            {"name": name, "ha": ha} for name, ha in sorted(others.items(), key=lambda i: -i[1])
        ],
    }


@contextmanager
def connect():
    if not PATH.is_file():
        raise HTTPException(503, "Meža reģistra dati vēl nav sagatavoti.")
    with READ_ONLY.connect(PATH, timeout=2) as db:
        yield db


def _natural(stand):
    return [int(part) if part.isdigit() else 0 for part in re.split(r"[.]", stand or "")]


def parcel_forest(reference, today=None):
    today = today or date.today()
    with connect() as db:
        meta = json.loads(db.execute("SELECT value FROM metadata WHERE key='meta'").fetchone()[0])
        rows = db.execute(
            "SELECT objectid,block,stand,area_ha,forest_ha,category,origin,inventory_year,restriction,"
            "plantation,trees FROM stands WHERE parcel=?",
            (reference,),
        ).fetchall()
    stands = sorted(
        (describe(row, today) for row in rows),
        key=lambda s: (_natural(s["block"]), _natural(s["stand"])),
    )
    years = sorted({s["inventoryYear"] for s in stands if s["inventoryYear"]})
    summary = summarise(stands) if stands else None
    result = {
        "reference": reference,
        "covered": bool(stands),
        "recordCount": len(stands),
        "stands": stands[:MAX_STANDS],
        "inventoryYears": [years[0], years[-1]] if years else [],
        "source": {
            **SOURCE,
            "updated": meta.get("sourceUpdated"),
            "importedAt": meta.get("importedAt"),
        },
        "note": (
            "Krāja nav reģistra lauks: tā aprēķināta kā šķērslaukums × augstums × veidskaitlis. "
            "Koksne bieži tiek pārdota atsevišķi no zemes, tāpēc darījumu cenas var neatspoguļot mežaudzes vērtību."
        ),
    }
    if summary:
        result["summary"] = summary
    return result


@router.get("/parcel/{reference}")
def get_parcel_forest(reference: str):
    if not re.fullmatch(r"\d{11}", reference):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    return parcel_forest(reference)
