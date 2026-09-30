"""Refresh verified location artwork. Run with PYTHONPATH=backend backend/.venv/bin/python.

Catalogue registration verifies the artwork, not permission for public reuse.
Unreviewed symbols remain development previews. Company data is never edited.
"""
import argparse
import hashlib
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = "https://gerboni.kulturaskarte.lv"
SUPPLEMENT_FILE = ROOT / "scripts/location-symbol-sources.json"


def fetch(url):
    with urlopen(url, timeout=30) as response:
        return response.read()


def catalogue_cards(content):
    pattern = r'<a href="(/emblem/details/\d+)">\s*<img alt="([^"]*)" src="([^"]*)"'
    return [{"source_url": CATALOGUE + path, "title": html.unescape(title),
             "image_url": CATALOGUE + html.unescape(image)}
            for path, title, image in re.findall(pattern, content)]


def load_catalogue():
    first = fetch(CATALOGUE + "/emblem?orderBy=nameasc&listtype=grid").decode()
    pages = [int(number) for number in re.findall(r'[?&](?:amp;)?page=(\d+)', first)]
    if not pages or not catalogue_cards(first):
        raise ValueError("Catalogue markup changed; inspect the official source")
    last = max(pages)
    if last > 200:
        raise ValueError("Unexpected catalogue pagination")
    with ThreadPoolExecutor(max_workers=4) as pool:
        contents = list(pool.map(lambda page: fetch(
            f"{CATALOGUE}/emblem?page={page}&orderBy=nameasc&listtype=grid").decode(), range(2, last + 1)))
    records = catalogue_cards(first)
    for content in contents:
        cards = catalogue_cards(content)
        if not cards:
            raise ValueError("Incomplete catalogue response")
        records.extend(cards)
    return list({record["source_url"]: record for record in records}.values())


def city_genitive(name):
    # Latvian place-name inflection, used only for exact typed catalogue titles.
    if name.endswith("pils"):
        return name
    if name.endswith(("a", "e")):
        return name + "s"
    if name.endswith("i"):
        return name[:-1] + "u"
    if name.endswith("s"):
        return name[:-1] + "a"
    return name


def match_record(name, records, ambiguous):
    if name in ambiguous:
        return None
    if name.endswith(" pag."):
        titles = {name[:-5] + " pagasta ģerbonis"}
    else:
        stem = city_genitive(name)
        titles = {f"{stem} pilsētas ģerbonis", f"{stem} valstspilsētas ģerbonis"}
    matches = [record for record in records if " ".join(record["title"].split()) in titles]
    # Never choose between multiple versions or replace a parish/city with a novads.
    return matches[0] if len(matches) == 1 else None


def ambiguous_locations():
    from atlas.db import engine
    from sqlalchemy import text
    with engine().connect() as connection:
        rows = connection.execute(text("""
            SELECT trim(data->>'Juridiska_adrese_ATVK_nosaukums') AS name,
                   array_agg(DISTINCT data->>'Juridiska_adrese_ATVK_kods') AS codes
            FROM source_records
            WHERE table_name = 'pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata'
              AND data->>'Taksacijas_gads' = (
                  SELECT max(data->>'Taksacijas_gads') FROM source_records
                  WHERE table_name = 'pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata')
            GROUP BY 1
            HAVING count(DISTINCT data->>'Juridiska_adrese_ATVK_kods') > 1
        """))
        return {row.name: row.codes for row in rows}


def image_extension(payload):
    if payload.startswith(b"\xff\xd8"):
        return "jpg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if payload.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    raise ValueError("Expected an official JPEG, PNG or GIF image")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue-cache", type=Path, help="Previously retrieved official catalogue JSON")
    parser.add_argument("--api", default="http://127.0.0.1:8100")
    args = parser.parse_args()
    records = json.loads(args.catalogue_cache.read_text()) if args.catalogue_cache else load_catalogue()
    options = json.loads(fetch(args.api.rstrip("/") + "/api/v1/discovery/options"))
    names = [place["municipality"] for place in options["places"]]
    ambiguous = ambiguous_locations()
    selected = {source["name"]: source for source in json.loads(SUPPLEMENT_FILE.read_text())}
    for name in names:
        if name not in selected and (record := match_record(name, records, ambiguous)):
            selected[name] = {**record, "name": name, "public_use": False, "usage_status": "unreviewed"}
    # Ambiguous source geography always wins over presentation metadata.
    selected = {name: source for name, source in selected.items() if name not in ambiguous}
    places, sources, files = {}, [], {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        payloads = list(pool.map(lambda source: fetch(source["image_url"]), selected.values()))
    for source, payload in zip(selected.values(), payloads):
        digest = hashlib.sha256(payload).hexdigest()
        filename = digest[:16] + "." + image_extension(payload)
        entry = {"label": source["name"], "symbol": "/location-symbols/" + filename,
                 "public_use": source["public_use"]}
        places[source["name"]] = entry
        if source.get("districts_source"):
            content = html.unescape(re.sub(r"<[^>]+>", " ", fetch(source["districts_source"]).decode()))
            match = re.search(r"sadalīta sešos administratīvos rajonos\s*[–—-]\s*(.*?)\.", content, re.S)
            if not match:
                raise ValueError("District list changed; inspect the official source")
            districts = [name.strip() for name in match[1].split(",")]
            if len(districts) != 6:
                raise ValueError("Unexpected district count")
            for district in districts:
                places[district] = {**entry, "label": f'{source["name"]} · {district}'}
        files[filename] = payload
        sources.append({**source, "file": filename, "sha256": digest})
    result = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "catalogue_url": CATALOGUE + "/emblem", "sources": sources, "places": places,
        "coverage": {"options": len(names), "matched": sum(name in places for name in names),
                     "unmatched": [name for name in names if name not in places],
                     "ambiguous": {name: codes for name, codes in ambiguous.items() if name in names}},
    }
    # Stage all network reads and validation before replacing the manifest.
    assets = ROOT / "apps/web/public/location-symbols"
    assets.mkdir(parents=True, exist_ok=True)
    for filename, payload in files.items():
        (assets / filename).write_bytes(payload)
    manifest = ROOT / "apps/web/lib/location-symbols.json"
    staged = manifest.with_suffix(".json.tmp")
    staged.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    staged.replace(manifest)
    print(f'Imported {len(sources)} symbols; {result["coverage"]["matched"]}/{len(names)} current options covered')
    print("Unmatched: " + ", ".join(result["coverage"]["unmatched"]))


if __name__ == "__main__":
    main()
