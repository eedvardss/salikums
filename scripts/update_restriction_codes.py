"""Refresh public restriction labels from the VZD open-data classifier (CC BY 4.0)."""

import argparse
import csv
import io
import json
from pathlib import Path
from urllib.request import urlopen

PACKAGE = "atis-datu-un-kadastra-objektu-apgrutinajumu-klasifikators"
SOURCE = f"https://data.gov.lv/dati/dataset/{PACKAGE}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Use a downloaded official CSV")
    args = parser.parse_args()
    with urlopen(
        f"https://data.gov.lv/dati/api/3/action/package_show?id={PACKAGE}", timeout=30
    ) as response:
        metadata = json.load(response)["result"]
    resource = next(r for r in metadata["resources"] if r["format"].upper() == "CSV")
    if not resource["url"].startswith("https://data.gov.lv/"):
        raise ValueError("Unexpected classifier download host")
    if args.csv:
        content = args.csv.read_bytes()
    else:
        with urlopen(resource["url"], timeout=30) as response:
            content = response.read()
    codes = {}
    for row in csv.DictReader(io.StringIO(content.decode("utf-8-sig"))):
        code = row["Kods"].strip()
        if len(code) != 10 or not code.isdigit() or code[0] not in "78":
            continue
        description = row["Apraksts"].strip()
        if not description or code in codes:
            raise ValueError(f"Missing or duplicate classification: {code}")
        codes[code] = description
    if len(codes) < 200:
        raise ValueError("Unexpectedly incomplete classifier")
    output = {
        "source": SOURCE,
        "resource": resource["url"],
        "updated": resource["last_modified"],
        "publisher": "Valsts zemes dienests",
        "licence": "CC BY 4.0",
        "codes": dict(sorted(codes.items())),
    }
    target = Path(__file__).resolve().parents[1] / "apps/web-shared/lib/restriction-codes.json"
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(f"Saved {len(codes)} official restriction descriptions")


if __name__ == "__main__":
    main()
