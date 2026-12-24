#!/usr/bin/env python3
"""Refresh official CKAN metadata for datasets cited by research notes.

An internal research tool: it reads the research notes (Markdown) kept outside this repository,
by default in a sibling checkout ``../salikums-internal/docs/research``, and writes
``public-source-catalogue.json`` next to them. Pass ``--research-dir`` / ``--output`` to use other paths.

This is a discovery inventory, not a data importer or a reuse approval.
Resource URLs are recorded, never fetched. No person records are collected.
"""

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESEARCH = ROOT.parent / "salikums-internal" / "docs" / "research"
DATASET = re.compile(r"https://data\.gov\.lv/dati/(?:lv/|en/)?dataset/([a-zA-Z0-9_-]+)")
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?id="


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--research-dir",
        type=Path,
        default=DEFAULT_RESEARCH,
        help="Directory of research notes (*.md) to scan",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Catalogue JSON to write (default: RESEARCH_DIR/public-source-catalogue.json)",
    )
    args = parser.parse_args()
    research = args.research_dir.resolve()
    if not research.is_dir():
        raise SystemExit(f"Research notes not found: {research} (pass --research-dir)")
    output = args.output or research / "public-source-catalogue.json"
    references = {}
    for document in sorted(research.glob("*.md")):
        for dataset in DATASET.findall(document.read_text()):
            references.setdefault(dataset, set()).add(document.name)
    entries = {}
    errors = []
    checked = datetime.now(UTC).isoformat()
    for dataset, documents in sorted(references.items()):
        url = CATALOG + quote(dataset, safe="")
        try:
            with urlopen(
                Request(url, headers={"User-Agent": "CompanyAtlas-source-catalogue/1.0"}),
                timeout=30,
            ) as response:
                body = response.read(4 * 1024 * 1024 + 1)
            if len(body) > 4 * 1024 * 1024:
                raise ValueError("Metadata size limit exceeded")
            payload = json.loads(body)
            if payload.get("success") is not True:
                raise ValueError("CKAN did not return success")
            data = payload["result"]
            key = data["id"]
            if key in entries:
                entries[key]["research_documents"] = sorted(
                    set(entries[key]["research_documents"]) | documents
                )
                continue
            entries[key] = {
                "id": key,
                "name": data["name"],
                "title": data.get("title"),
                "catalogue_url": "https://data.gov.lv/dati/dataset/" + data["name"],
                "publisher": (data.get("organization") or {}).get("title"),
                "license_id": data.get("license_id"),
                "license_title": data.get("license_title"),
                "metadata_modified": data.get("metadata_modified"),
                "research_documents": sorted(documents),
                "verification": "catalogue_metadata_only",
                "resources": [
                    {
                        field: row.get(field)
                        for field in (
                            "id",
                            "name",
                            "url",
                            "format",
                            "last_modified",
                            "datastore_active",
                            "size",
                        )
                    }
                    for row in data.get("resources", [])
                ],
            }
        except Exception as error:  # noqa: BLE001 - one bad catalogue entry is recorded, the run goes on
            errors.append(
                {
                    "dataset": dataset,
                    "catalogue_api": url,
                    "error": str(error),
                    "research_documents": sorted(documents),
                }
            )
    if not entries:
        raise SystemExit("No metadata retrieved; previous inventory preserved")
    result = {
        "checked_at": checked,
        "scope": "Datasets cited in local research; not the entire Latvian catalogue",
        "datasets": sorted(entries.values(), key=lambda row: row["name"]),
        "errors": errors,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(output)
    print(json.dumps({"datasets": len(entries), "errors": len(errors), "output": str(output)}))


if __name__ == "__main__":
    main()
