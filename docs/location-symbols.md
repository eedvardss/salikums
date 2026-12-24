# Location symbols

> **Display is switched off (December 2026).** Most coats of arms need the municipality's permission or are unreviewed, so the app shows a map pin for every place. The images are not redistributed in this repository (`scripts/update_location_symbols.py` downloads them into the git-ignored `apps/web/public/location-symbols/`; a private copy is kept in the internal repo); `apps/web-shared/lib/location-symbols.json` stays. Set `COATS_OF_ARMS_ENABLED` in `apps/web-shared/components/location-picker.tsx` to turn them back on once their use is cleared.

The location picker shows small, unmodified sourced artwork beside source-derived place labels. Unknown or ambiguous locations keep a neutral map pin. The current import covers 83 of the 100 discovery options with 78 distinct location symbols (Rīga's six districts share its city crest). Six options are cleared for production; 77 have verified artwork available only in the development preview, including the explicitly documented historical Cenu parish reference.

The 30 September 2026 source audit (internal notes) adds 30 imported exact city/parish symbols and records one further verified artwork candidate, including Raunas pagasts. Four other screenshot gaps still lack verified exact artwork in the reviewed sources; they keep pins rather than borrowing another place's crest.

## Refresh

From the project root, with the database and API running:

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/update_location_symbols.py
backend/.venv/bin/python -m unittest discover -s scripts -p 'test_location_symbols.py'
```

The updater reads the Ministry of Culture's [heraldry catalogue](https://gerboni.kulturaskarte.lv/emblem), the current discovery options and source ATVK identifiers. It selects exact city/parish titles and does not infer a city or parish identity from a municipality title or choose among multiple catalogue versions. Verified municipal and institutional sources supplement the catalogue in `scripts/location-symbol-sources.json`. This is sourced presentation metadata, not hardcoded company/person records.

The generated `apps/web-shared/lib/location-symbols.json` records source URLs, image hashes, usage status and matched/unmatched coverage. `generated_at` is the manifest creation time; each source’s `artwork_retrieved_at` is the actual asset retrieval time. `catalogue_input` distinguishes a remote catalogue read from a cached snapshot. Coverage distinguishes production-cleared artwork from preview-only artwork. Images are local files, so opening the dropdown sends no requests to external image hosts. All downloads validate before the manifest is atomically replaced. `--catalogue-cache PATH` can reuse a previously fetched official catalogue during development. `--reuse-existing-assets` reuses an original only when its source name and exact image URL match the earlier manifest and its local hash, filename and file signature still agree. The original retrieval date is retained; this mode does not claim a fresh remote image verification. Normal refreshes download all originals. An optional `--artwork-cache PATH` accepts additional previously verified originals whose metadata names the exact source URL, hashed local filename and original `artwork_retrieved_at`; those files pass the same checks. No permission flags come from the cache. This run reused the previously downloaded LNB PNGs after their host temporarily stopped responding.

JPEG, PNG and GIF originals keep their original encoding. Ogre, Saldus, Liepāja, Preiļi, Krāslava and Ludza currently use explicitly captioned monochrome reference originals from the official gazette. No crest is recoloured or redrawn. Ikšķile is a documented identity exception: its current municipal city page explicitly assigns the 2010 registered blazon whose catalogue title still names the former municipality. This does not enable broad municipality-to-city matching.

If the local Python trust store cannot verify an issuer or a TLS handshake stalls, the downloader can use system `curl` with certificate verification still enabled. HTTP errors and invalid image responses fail the import; all changes wait until every selected asset has validated.

Rīga district names are extracted from the official district list. Filtering still submits original municipality values; the `Rīga ·` prefix is presentation only. Searching `Rīga` also finds its districts.

The source currently contains two distinct ATVK codes for `Salas pag.`. The importer detects this generically from the latest source year and leaves it unillustrated. Other unmatched names are listed in the manifest; absence of an imported symbol does not mean the place has no coat of arms.

## Usage status

- Rīga: section 22 of https://www.vestnesis.lv/op/2025/3.4 allows private use provided it does not misrepresent legal status. The image identifies a location, not Company Atlas or a municipal affiliation.
- Jūrmala: section 7.4 of https://likumi.lv/ta/id/352485-par-jurmalas-valstspilsetas-simboliku requires municipal coordination. Its new colour artwork comes from the official heraldry catalogue.
- The 30 imported additions reviewed on 30 September 2026 use exact municipal or institutional reference artwork. Current permission clauses are recorded where reviewed; reference publications from 1998 and 2002 establish identity rather than current permission. All additions remain preview-only.
- Talsi and Ģibuļu pagasts: current section 5 permits private use that does not mislead about legal status, but the directory’s applicable production basis has not been marked as confirmed. Kuldīga asks for coordination; Dobele and Liepāja have commercial permission requirements. These conditions are retained in the source records.
- Other catalogue symbols: registration verifies identity of the artwork; it does not establish unrestricted public reuse. Their usage status is `unreviewed`.

Only entries with `public_use: true` render crests in production. Other artwork is a local development design preview; production retains the map pin. Document permission or an applicable confirmed reuse basis before enabling an entry. No claims of municipal endorsement or blanket licence are made.

The 2 October 2026 follow-up audit (internal notes) rechecks all 100 live options, all existing assets and the freshly retrieved 523-record official catalogue. Naujenes pagasts now has its exact municipal original imported successfully; its former download limitation is resolved. Its current regulation requires permission for commercial use, so it remains preview-only. Eighteen exact identity gaps retain pins and are documented individually, including a historical Cenu pagasts reference that is not treated as a current municipal original.

A second pass subsequently imports Cenu's original captioned 2001 parish artwork directly from the University of Latvia thesis. This follows the existing historical-reference preview approach; its current municipal status and production reuse remain unconfirmed. Seventeen gaps retain pins. The first audit and its screenshots preserve the earlier 82-option verification state.

For an embedded PDF original, `image_url` references the source PDF and `pdf_image` specifies its reviewed page, caption, XObject and document/image SHA-256 hashes. The updater extracts the original JPEG stream without rasterising, cropping or re-encoding. A changed PDF, caption, object or image requires a new review. Install `scripts/requirements-location-symbols.txt` into the importer's Python environment for fresh PDF downloads; existing verified image caches can still be reused without that optional dependency. Under `--reuse-existing-assets`, previously reviewed district labels are retained only when their source/artwork URLs and all six current option names still agree.
