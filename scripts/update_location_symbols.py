"""Refresh verified location artwork. Run with PYTHONPATH=backend backend/.venv/bin/python.

Catalogue registration verifies the artwork, not permission for public reuse.
Unreviewed symbols remain development previews. Company data is never edited.
"""

import argparse
import hashlib
import html
import json
import re
import shutil
import ssl
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = "https://gerboni.kulturaskarte.lv"
SUPPLEMENT_FILE = ROOT / "scripts/location-symbol-sources.json"


def fetch(url):
    try:
        with urlopen(url, timeout=30) as response:
            return response.read()
    except URLError as error:
        # System TLS can handle missing Python issuers or a stalled handshake.
        # Curl still verifies the certificate; never bypass TLS verification.
        if not isinstance(error.reason, (ssl.SSLCertVerificationError, TimeoutError)) or not shutil.which(
            "curl"
        ):
            raise
        return subprocess.run(
            [
                shutil.which("curl"),
                "--fail",
                "--location",
                "--silent",
                "--show-error",
                "--max-time",
                "30",
                "--url",
                url,
            ],
            check=True,
            capture_output=True,
            timeout=35,
        ).stdout


def catalogue_cards(content):
    pattern = r'<a href="(/emblem/details/\d+)">\s*<img alt="([^"]*)" src="([^"]*)"'
    return [
        {
            "source_url": CATALOGUE + path,
            "title": html.unescape(title),
            "image_url": CATALOGUE + html.unescape(image),
        }
        for path, title, image in re.findall(pattern, content)
    ]


def load_catalogue():
    first = fetch(CATALOGUE + "/emblem?orderBy=nameasc&listtype=grid").decode()
    pages = [int(number) for number in re.findall(r'[?&](?:amp;)?page=(\d+)', first)]
    if not pages or not catalogue_cards(first):
        raise ValueError("Catalogue markup changed; inspect the official source")
    last = max(pages)
    if last > 200:
        raise ValueError("Unexpected catalogue pagination")
    with ThreadPoolExecutor(max_workers=4) as pool:
        contents = list(
            pool.map(
                lambda page: fetch(f"{CATALOGUE}/emblem?page={page}&orderBy=nameasc&listtype=grid").decode(),
                range(2, last + 1),
            )
        )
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
    from sqlalchemy import text

    from atlas.db import engine

    with engine().connect() as connection:
        rows = connection.execute(
            text("""
            SELECT trim(data->>'Juridiska_adrese_ATVK_nosaukums') AS name,
                   array_agg(DISTINCT data->>'Juridiska_adrese_ATVK_kods') AS codes
            FROM source_records
            WHERE table_name = 'pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata'
              AND data->>'Taksacijas_gads' = (
                  SELECT max(data->>'Taksacijas_gads') FROM source_records
                  WHERE table_name = 'pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata')
            GROUP BY 1
            HAVING count(DISTINCT data->>'Juridiska_adrese_ATVK_kods') > 1
        """)
        )
        return {row.name: row.codes for row in rows}


def image_extension(payload):
    if payload.startswith(b"\xff\xd8"):
        return "jpg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if payload.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    raise ValueError("Expected an official JPEG, PNG or GIF image")


def extract_pdf_artwork(payload, selection):
    """Preserve a reviewed embedded JPEG, without rasterising or re-encoding it."""
    if hashlib.sha256(payload).hexdigest() != selection["document_sha256"]:
        raise ValueError("Source PDF changed; review the caption and artwork again")
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise RuntimeError("PDF artwork extraction requires pypdf in this Python environment") from error
    page_number = selection["page"]
    reader = PdfReader(BytesIO(payload))
    if type(page_number) is not int or not 1 <= page_number <= len(reader.pages):
        raise ValueError("Invalid source PDF page")
    page = reader.pages[page_number - 1]
    caption = " ".join(selection["caption"].split())
    if not caption or caption not in " ".join(page.extract_text().split()):
        raise ValueError("Reviewed artwork caption is missing from source PDF page")
    artwork = page["/Resources"]["/XObject"][selection["xobject"]].get_object()
    if artwork.get("/Subtype") != "/Image" or artwork.get("/Filter") != "/DCTDecode":
        raise ValueError("Expected a standalone embedded JPEG original")
    original = artwork.get_data()
    if image_extension(original) != "jpg" or hashlib.sha256(original).hexdigest() != selection["sha256"]:
        raise ValueError("Embedded artwork failed integrity check")
    return original


def download_artwork(source, cached_sources, assets, cached_at):
    cached = cached_sources.get(source["name"])
    if (
        cached
        and cached["image_url"] == source["image_url"]
        and cached.get("pdf_image") == source.get("pdf_image")
    ):
        filename = cached["file"]
        if Path(filename).name != filename:
            raise ValueError("Invalid cached asset path")
        payload = (assets / filename).read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != cached["sha256"] or filename != digest[:16] + "." + image_extension(payload):
            raise ValueError(f'Cached artwork failed integrity check: {source["name"]}')
        if source.get("pdf_image") and digest != source["pdf_image"]["sha256"]:
            raise ValueError("Cached image differs from reviewed PDF artwork")
        return payload, cached.get("artwork_retrieved_at", cached_at)
    try:
        payload = fetch(source["image_url"])
        if source.get("pdf_image"):
            payload = extract_pdf_artwork(payload, source["pdf_image"])
        image_extension(payload)
        return payload, datetime.now(UTC).isoformat()
    except Exception as error:
        raise RuntimeError(
            f'Artwork download failed for {source["name"]} ({source["image_url"]}): {error}'
        ) from error


def cached_districts(source, cached, names, symbol):
    previous = next((item for item in cached.get("sources", []) if item["name"] == source["name"]), {})
    if (
        previous.get("districts_source") != source["districts_source"]
        or previous.get("image_url") != source["image_url"]
    ):
        return None
    prefix = source["name"] + " · "
    districts = [
        (name, place["label"])
        for name, place in cached.get("places", {}).items()
        if name != source["name"] and place["symbol"] == symbol and place["label"].startswith(prefix)
    ]
    if len(districts) != 6 or any(name not in names or label != prefix + name for name, label in districts):
        return None
    return districts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue-cache", type=Path, help="Previously retrieved official catalogue JSON")
    parser.add_argument(
        "--reuse-existing-assets",
        action="store_true",
        help="Reuse matching local originals after hash/signature verification; preserve their retrieval dates",
    )
    parser.add_argument(
        "--artwork-cache",
        type=Path,
        help="Additional verified artwork metadata; referenced hashed files must exist in the local asset folder",
    )
    parser.add_argument("--api", default="http://127.0.0.1:8100")
    args = parser.parse_args()
    records = json.loads(args.catalogue_cache.read_text()) if args.catalogue_cache else load_catalogue()
    options = json.loads(fetch(args.api.rstrip("/") + "/api/v1/discovery/options"))
    names = [place["municipality"] for place in options["places"]]
    ambiguous = ambiguous_locations()
    supplements = json.loads(SUPPLEMENT_FILE.read_text())
    selected = {source["name"]: source for source in supplements if source.get("import_enabled", True)}
    pending = [source for source in supplements if not source.get("import_enabled", True)]
    for name in names:
        if name not in selected and (record := match_record(name, records, ambiguous)):
            selected[name] = {**record, "name": name, "public_use": False, "usage_status": "unreviewed"}
    # Ambiguous source geography always wins over presentation metadata.
    selected = {name: source for name, source in selected.items() if name not in ambiguous}
    assets = ROOT / "apps/web/public/location-symbols"
    manifest = ROOT / "apps/web/lib/location-symbols.json"
    cached = json.loads(manifest.read_text()) if args.reuse_existing_assets and manifest.exists() else {}
    cached_sources = {source["name"]: source for source in cached.get("sources", [])}
    if args.artwork_cache:
        additional = json.loads(args.artwork_cache.read_text())
        for source in additional["sources"]:
            if not source.get("artwork_retrieved_at"):
                raise ValueError("Additional artwork cache requires its original retrieval timestamp")
            cached_sources[source["name"]] = source
    places, sources, files = {}, [], {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        payloads = list(
            pool.map(
                lambda source: download_artwork(source, cached_sources, assets, cached.get("retrieved_at")),
                selected.values(),
            )
        )
    for source, (payload, artwork_retrieved_at) in zip(selected.values(), payloads, strict=True):
        digest = hashlib.sha256(payload).hexdigest()
        filename = digest[:16] + "." + image_extension(payload)
        entry = {
            "label": source["name"],
            "symbol": "/location-symbols/" + filename,
            "public_use": source["public_use"],
        }
        places[source["name"]] = entry
        if source.get("districts_source"):
            districts = (
                cached_districts(source, cached, names, entry["symbol"])
                if args.reuse_existing_assets
                else None
            )
            if districts is None:
                content = html.unescape(re.sub(r"<[^>]+>", " ", fetch(source["districts_source"]).decode()))
                match = re.search(r"sadalīta sešos administratīvos rajonos\s*[–—-]\s*(.*?)\.", content, re.S)
                if not match:
                    raise ValueError("District list changed; inspect the official source")
                labels = [name.strip() for name in match[1].split(",")]
                if len(labels) != 6:
                    raise ValueError("Unexpected district count")
                districts = [(district, f'{source["name"]} · {district}') for district in labels]
            for district, label in districts:
                places[district] = {**entry, "label": label}
        files[filename] = payload
        sources.append(
            {**source, "file": filename, "sha256": digest, "artwork_retrieved_at": artwork_retrieved_at}
        )
    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "catalogue_input": "cached_snapshot" if args.catalogue_cache else "remote",
        "catalogue_url": CATALOGUE + "/emblem",
        "sources": sources,
        "places": places,
        "pending_sources": pending,
        "coverage": {
            "options": len(names),
            "matched": sum(name in places for name in names),
            "public_use_matched": sum(name in places and places[name]["public_use"] for name in names),
            "preview_only_matched": sum(name in places and not places[name]["public_use"] for name in names),
            "unmatched": [name for name in names if name not in places],
            "ambiguous": {name: codes for name, codes in ambiguous.items() if name in names},
        },
    }
    # Stage all network reads and validation before replacing the manifest.
    assets.mkdir(parents=True, exist_ok=True)
    for filename, payload in files.items():
        (assets / filename).write_bytes(payload)
    staged = manifest.with_suffix(".json.tmp")
    staged.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    staged.replace(manifest)
    print(
        f'Imported {len(sources)} symbols; {result["coverage"]["matched"]}/{len(names)} current options covered'
    )
    print(
        f'Production cleared: {result["coverage"]["public_use_matched"]}; preview only: {result["coverage"]["preview_only_matched"]}'
    )
    print("Unmatched: " + ", ".join(result["coverage"]["unmatched"]))


if __name__ == "__main__":
    main()
