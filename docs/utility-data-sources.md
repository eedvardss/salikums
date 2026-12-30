# Property utility context

Verified 2026-10-02. Data are fetched from fixed public URLs without registration.

## Implemented

- **SPRK heat tariffs:** the regulator links its public [Infogram map](https://infogram.com/siltumenergijas-apgades-pakalpojumu-tarifu-karte-1hxr4zloongo6yo) from [Tarifi](https://www.sprk.gov.lv/lv/tarifi-9). Its embedded data contain 199 service-area records, last updated 2026-10-01. 198 have valid coordinates; one malformed coordinate is omitted from the map. Locality matching is exact, not nearest-provider inference. Katlakalns reports Ķekavas nami 104.16 EUR/MWh without VAT; Riga reports Rīgas siltums 80.96. These are publication facts, not a building heating bill or proof of connection. Source update date is not represented as an individual tariff effective date.
- **Rīgas Siltums heating arrears:** the [monthly building-debt list](https://www.rs.lv/saturs/daudzdzivoklu-maju-ipasnieku-paradi) (PDF, the current monthly bill excluded). Fetched only by the scheduled refresh; see [the next section](#rīgas-siltums-heating-arrears-scheduled).
- **Rīgas ūdens: paused (not shown) since 2 December 2026.** The [monthly reports page](https://www.rigasudens.lv/lv/maksajumu-paradi-daudzdzivoklu-majas) used to link a building-debt PDF and a repayment-balance PDF (e.g. `/sites/default/files/04.09.2026.pdf` and `…_MP.pdf`, both dated inside the PDF). With the Oct/Nov 2026 move to WordPress the list disappeared: every old URL now 301-redirects to the homepage, and on 2 December 2026 the new sitemap, WP REST search, its 729 public PDFs, the billing/manager pages, news and data.gov.lv had no successor and no statement about stopping. The menu link was still live in the 16 October 2026 Wayback capture; the newest archived edition is `05.08.2025.pdf`/`05.08.2025_MP.pdf` (as of 4 August 2025; see the dry-run statistics below), and the current parser reads it completely. The parser, link discovery and their tests stay in `backend/atlas/maps/context/utilities.py`. **To switch it back on** when a list reappears: point `RU_PAGE` at the new page, let the link filter accept the new site's `/app/uploads/YYYY/MM/` paths (it only accepts `/sites/default/files/`), check one edition still parses (address, two+ spaces, amount with cents, optional `kavē`), then give it a scheduled importer like `import_heating_arrears`. Contact for a definite answer: klienti@rigasudens.lv / piedzina@rigasudens.lv. Separately from this paused live feed, a complete official report can be imported by hand as a dated **historical layer** (next section).

Tariffs are fetched when needed. Fetches have a six-second timeout and one retry for transient network/5xx errors only. Verified tariffs persist atomically under ignored `.runtime/utility-sources` and remain fresh for six hours across restarts. During an upstream failure, a snapshot fetched within the past 24 hours may be served with explicit stale metadata and disclosure copy; older snapshots are rejected. Failures back off for ten seconds, and partial/stale HTTP responses use `no-store`. No user queries or addresses are persisted as cache keys. For debts, only an exact Riga locality plus normalized building address can return debt. Building suffixes and apartment suffixes remain distinct; a separated apartment suffix can resolve to its building, while ambiguous unseparated hyphenation is omitted. Missing records, source failure, or uncertain identity never become zero debt. All records state whole-building scope, and no individual resident debt is collected. A company at the address does not inherit the building's debt.

API: `/api/v1/map/utilities?address=...` (its `historicalWaterArrears` field is described below); tariff point layer: `/api/v1/map/utilities/tariffs?bbox=...`. `PlaceUtilities` hides itself when there is nothing to say; for a Rīga building it always says where the heating list stands.

## Rīgas Siltums heating arrears (scheduled)

`python -m atlas.refresh run heating-arrears` (daily once approved) runs `atlas.maps.context.import_heating_arrears`: it finds the PDF the provider currently links, ties each row to one building of the VZD address register and atomically replaces `.runtime/utility-sources/heating-arrears/active.json`. The API only reads that file, so visitors never trigger a fetch.

**Last good list.** A failed download, a page without a dated list, an unreadable row, under 80% of the previous row count (1,000 rows on the first import), under 80% of rows matched, a list older than the published one, or one over 75 days old exits non-zero and changes nothing. The refresh then reports the failure like any other source; the old list stays, always with its own date. After three days without a good check the page also says when the last one was. If the list really did shrink, check it, then run the importer once with `--accept-smaller`. `--dry-run` only prints the counts.

**Matching** (`listed_address.py`). A row counts only when it leads to exactly one active building in the register:

- the address as written, after spacing is evened out ("16.līnija" = "16. līnija", "78 A" = "78A");
- a shortened first name, when exactly one Rīga street has that initial, surname and street type. Two candidate streets mean no match, even if only one has the house number;
- "Brīvības iela" with a number above the last one the register has on Brīvības iela (200) is looked up on Brīvības gatve, the same road's continuation. The numbers both names share stay unmatched. No other street type is ever swapped.

Rows naming several buildings, or a building the register does not have, and two rows for one building are left out and counted (`unplaced_rows`). The page shows that count to anyone whose building is not found.

**Counts for the list of 1 December 2026:** 2,442 rows, EUR 6,926,787.39. Matched 2,341 (EUR 6,639,404.39), up from 2,105 (EUR 5,999,531.98). Not matched: 101 (EUR 287,383.00), of which 87 name several buildings or carry an unclear suffix and 14 are not in the register.

## Rīgas ūdens historical arrears layer (manual import)

Map layer "Ūdens maksājumu parādi (ziņoti uz DD.MM.YYYY)" (Rīga section, group "Mājokļa izmaksas") and a place-panel line. It shows **one** complete official Rīgas ūdens report, imported by the owner from a local PDF and dated by the date printed inside that report. It is not a live balance, and it is not in `refresh_sources.py`. Amounts are whole-building totals, never a resident's, apartment's or registered company's debt. A building absent from the report is unknown, not €0. Report rows that cannot be tied to exactly one register address are not drawn.

**Availability (checked 2 December 2026).** The editions the owner asked for — `06.05.2026.pdf` (balances as of 2026-05-05) and `04.06.2026.pdf` (as of 2026-06-03) — cannot be retrieved: the old URLs 301 to the homepage, and they are absent from the Wayback Machine (CDX), Common Crawl (CC-MAIN-2026-08…47) and archive.today. Nothing real is loaded; the importer waits for a complete official PDF. Partial snippets are not accepted.

**Import** (from `backend/`):

```sh
.venv/bin/python -m atlas.maps.context.import_water_arrears \
  --pdf /path/to/06.05.2026.pdf \
  --source-url https://www.rigasudens.lv/sites/default/files/06.05.2026.pdf \
  [--repayment-pdf /path/to/06.05.2026_MP.pdf \
   --repayment-source-url https://www.rigasudens.lv/sites/default/files/06.05.2026_MP.pdf] \
  [--dry-run]
```

`--dry-run` prints the statistics and problems and publishes nothing. Exit code 0 = valid (and published unless dry run), 1 = validation problems (nothing published), 2 = unreadable input (not a PDF, no date, no address register). `--remove` unpublishes. The source URL must be the official `rigasudens.lv` https address the file was published at, even if the bytes came from an archive. The address register snapshot (`python -m atlas.addresses.import_register`) must exist.

**Validation (fails loudly).** The file must start with `%PDF-`; every page is extracted with pypdf `extract_text(extraction_mode="layout")` (as the live parser does) and must yield text. Records come from the same `parse_debts`; an independent pass counts every line that looks like a data row (text, then an amount with cents, optionally signed or followed by a word) and gives it exactly one category: *parsed* (one Rīga building, positive amount), *duplicate* (the building appears on more than one row: all its rows are excluded, never resolved by picking one), *non-positive* (zero or negative, dropped exactly as `parse_debts` drops them), *outside Rīga* (an address of another place with its own postcode) or *unparsed*. Any unparsed line, empty page or disagreement between the two passes refuses the import and lists the lines. Amounts must be EUR with exactly two decimals: `1 234.56`, `1 234,56`, `1234.56` (spaces or no-break spaces as thousands separators); `1.234,56`, `1,234.56` and bad grouping are unparsed. The as-of date is read inside the PDF and must be 0–7 days before the file-name date (`06.05.2026.pdf` → 2026-05-05 fits); otherwise the import is refused unless `--force-date` (recorded as `date_check: "forced"`). The debt and repayment reports must state the same date.

**Matching** to active Rīga building addresses of the VZD register snapshot (`TIPS_CD 108`, `STATUSS EKS`, no `DAT_BEIG`, valid `DD_E`/`DD_N`): first the exact standard address (`STD`, case/whitespace-normalised, postcode included); otherwise the shared building key (`building_identity.building_key`, the same identity the place panel uses) only if exactly one active Rīga address has that key. More than one → *ambiguous*, none → *unmatched*; neither is joined or drawn. No fuzzy matching.

**Counts.** `total_rows` = data-looking rows = `parsed_buildings` + `excluded_duplicate_rows` + `outside_riga_rows` + `non_positive_rows` + `unparsed_rows`; `parsed_buildings` = `matched_exact` + `matched_key` + `ambiguous` + `unmatched` (both checked by the importer). `sum_parsed_eur` sums the parsed buildings, `sum_matched_eur` only those drawn on the map.

**Publication.** `.runtime/utility-sources/water-arrears/active.json` (schema version 1), replaced atomically (temp file + rename, fsynced); the replaced one stays as `previous.json`. It holds provider, fixture flag, import time, address-register version and per report: kind, as-of date, source URL, file SHA-256, page count, date check, statistics, matched features (VZD code, `STD`, report address, lng/lat, amount, EUR, scope, match method) and the ambiguous, unmatched, duplicate and outside-Rīga building addresses (no personal data). The API rereads it when its modification time changes. In public mode it is served only with `ATLAS_UTILITY_DEBTS_APPROVED=true`, like the heating list.

**Dry run on the archived 2025-08-04 edition** (`05.08.2025.pdf`, SHA-256 `048c6aa2…f251`, 56 pages, from the Wayback Machine; not published as layer data): as of 2025-08-04, date check fits the file name, 3,297 data rows; 3,289 parsed buildings; 3,254 matched exactly, 35 by key (all postcode changes), 0 ambiguous, 0 unmatched; 6 duplicate rows excluded (3 buildings); 2 rows outside Rīga (Ulbroka); 0 non-positive; 0 unparsed; €2,464,261.87 parsed and matched. The `_MP` report: 16 rows, all parsed and matched exactly, €21,471.49. In the current address register no two active Rīga building addresses share a building key, so VZD-side ambiguity is a guard, not an observed case. Getting there needed two parser fixes that also apply to the live parsers: building keys now accept `prospekts`, `šoseja`, `krastmala`, `sēta` and `skvērs` (87 Rīga rows such as Kurzemes and Viestura prospekts were silently dropped before, and the RS list gains such buildings too), and the repayment flag is read as `Kavē` as well as `kavē` (one agreement was dropped before).

**Fixture for manual UI testing** (synthetic, labelled TESTA DATI everywhere; invented addresses, fake amounts such as 111.11; a duplicate pair, a row without a postcode, an Ulbroka row and a zero row). From `backend/`:

```sh
.venv/bin/python -m atlas.maps.context.water_arrears_fixture --out ../.runtime/water-arrears-fixture-pdfs
.venv/bin/python -m atlas.maps.context.import_water_arrears --fixture \
  --pdf ../.runtime/water-arrears-fixture-pdfs/02.12.2026.pdf \
  --source-url https://fixture.invalid/testa-dati/02.12.2026.pdf \
  --repayment-pdf ../.runtime/water-arrears-fixture-pdfs/02.12.2026_MP.pdf \
  --repayment-source-url https://fixture.invalid/testa-dati/02.12.2026_MP.pdf
```

It publishes only to `.runtime/utility-sources/water-arrears-fixture/active.json` (fixture source URLs must use a `.invalid` host; a fixture file is never served from the real folder or vice versa). The API serves it only when started with `ATLAS_ALLOW_FIXTURE_LAYERS=true` and not in public mode (e.g. stop the API, then `ATLAS_ALLOW_FIXTURE_LAYERS=true python3 scripts/dev.py`); it then takes precedence over a real import and is sent `no-store`. The invented addresses match no building in the real address register, so the map shows no fixture amounts; matching and the place lookup are covered by `backend/tests/test_water_arrears.py` with its own invented register. **Remove:** `.venv/bin/python -m atlas.maps.context.import_water_arrears --fixture --remove`, delete `.runtime/water-arrears-fixture-pdfs`, and restart the API without the variable. Without the variable the fixture is ignored even if left on disk.

## Rental yield: deliberately not manufactured

Gross annual rental yield is 12 × monthly rent ÷ purchase price × 100%. Net yield additionally needs vacancy, maintenance, insurance, management, taxes and other costs. A defensible map needs dated, licensed rent observations and comparable sale/purchase prices for the same property type and area, sample sizes, ranges and disclosed assumptions. VZD purchase transactions alone do not provide rental income. A cadastral value is not a market purchase-price estimate. The competitor screenshots do not identify the underlying rental observations or model validation, so no rental estimate/yield layer was added.

## Coverage boundaries

SPRK service-area coordinates are not network boundaries or connected-building markers. The RS and RU lists cover published Riga building accounts and can be partial, dated or temporarily unavailable; the historical RU layer is one dated report and says so. No nationwide debt inference, nearest-address matching, or household/person financial profile is created. The UI shows the source report and date so the underlying record remains checkable.
