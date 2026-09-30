# Location symbols

The location picker shows small, unmodified official artwork beside source-derived place labels. Unknown or ambiguous locations keep a neutral map pin. The current import covers 51 of the 100 discovery options with 46 distinct location symbols (Rīga's six districts share its city crest).

## Refresh

From the project root, with the database and API running:

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/update_location_symbols.py
backend/.venv/bin/python -m unittest discover -s scripts -p 'test_location_symbols.py'
```

The updater reads the Ministry of Culture's [heraldry catalogue](https://gerboni.kulturaskarte.lv/emblem), the current discovery options and source ATVK identifiers. It selects exact city/parish titles; it never substitutes a municipality crest or chooses among multiple catalogue versions. Verified municipal sources supplement the catalogue in `scripts/location-symbol-sources.json`. This is sourced presentation metadata, not hardcoded company/person records.

The generated `apps/web/lib/location-symbols.json` records source URLs, retrieval time, image hashes, usage status and matched/unmatched coverage. Images are local files, so opening the dropdown sends no requests to external image hosts. All downloads validate before the manifest is atomically replaced. `--catalogue-cache PATH` can reuse a previously fetched official catalogue during development.

Rīga district names are extracted from the official district list. Filtering still submits original municipality values; the `Rīga ·` prefix is presentation only. Searching `Rīga` also finds its districts.

The source currently contains two distinct ATVK codes for `Salas pag.`. The importer detects this generically from the latest source year and leaves it unillustrated. Other unmatched names are listed in the manifest; absence of an imported symbol does not mean the place has no coat of arms.

## Usage status

- Rīga: section 22 of https://www.vestnesis.lv/op/2025/3.4 allows private use provided it does not misrepresent legal status. The image identifies a location, not Company Atlas or a municipal affiliation.
- Jūrmala: section 7.4 of https://likumi.lv/ta/id/352485-par-jurmalas-valstspilsetas-simboliku requires municipal coordination. Its new colour artwork comes from the official heraldry catalogue.
- Other newly imported symbols: registration verifies identity of the artwork; it does not establish unrestricted public reuse. Their usage status is `unreviewed`.

Only entries with `public_use: true` render crests in production. Other artwork is a local development design preview; production retains the map pin. Document permission or an applicable confirmed reuse basis before enabling an entry. No claims of municipal endorsement or blanket licence are made.
