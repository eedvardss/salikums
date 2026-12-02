# Procurement plans and document history

Implemented on 2026-09-30. These features use official source occurrences and exact identifiers; they do not infer tender eligibility, awards received or payments to a contractor.

## CFLA procurement plans

The official [CFLA 2021–2027 procurement-plan resource](https://data.gov.lv/dati/dataset/eiropas-savienibas-fondu-21-27-perioda-lidzfinansetie-projekti/resource/4f492e16-1d9f-43eb-aa83-16d0d9aadf33) is CC0-1.0 according to its CKAN package metadata. The import verifies the resource and package IDs, CSV schema, licence, download host, payload bound and SHA-256 hash before an atomic table swap. It rejects unexpectedly large coverage drops (over 20%) unless the operator explicitly permits one. Source fields added later are not exposed automatically.

From the repository root:

```sh
backend/.venv/bin/python -m atlas.procurement.opportunities --folder .runtime/opportunities
```

This refreshes only `procurement_opportunities` and `procurement_plan_source`, retains one prior table, and records the observation time and source modification time. On 2026-09-30 the imported resource contained 2,594 plan occurrences, including 491 whose planned announcement date was on or after that date. Counts will change with future refreshes.

`GET /api/v1/opportunities` accepts `q`, `period=upcoming|all|undated`, `company`, `project`, `limit` (1–50) and `offset` (0–10,000). The upcoming boundary uses the current calendar date in Europe/Riga. Pagination uses planned date then a stable local occurrence ID. Identical published rows remain separate occurrences because the feed does not identify unique tenders.

Project links use the existing exact CFLA project-number key. A missing project in the local funding snapshot remains unlinked. Company context selects exact recipient/partner project participation; it does not mean the company is a suitable bidder. Search returns a visible match reason distinguishing procurement-subject matches from project/recipient matches.

The date is a **planned announcement date**, not a bid deadline. The feed cannot establish that a competition is open or still accepting bids. No procurement budget is supplied by this resource, so the UI shows none. Actual open notices require a separate current-version IUB notice/deadline integration; that is not implemented here.

## EIS document history

`procurement.documents.present` adds `history_reference`, equal to the existing occurrence `id`. It is a company number plus source file stem and source row, not a unique contract ID. Links encode this reference for `/procurement/contracts/[reference]` and `GET /api/v1/procurement/contracts/{reference}`.

Grouping requires a procurement ID, a document ID, the same lot number and both verified UR party registration numbers. Inside that context, only explicit `Noslegta_liguma_dok_ID` → `Saistita_liguma_ID` edges connect documents. A self-link is retained as the original document. Titles never establish a link. Missing verified context, conflicting parent IDs or a truncated candidate context return only the anchor occurrence with an explanation.

Identical public document states collapse buyer/supplier/source copies only in the display; every source occurrence and role remains accessible. Different dates, amounts, source links or identifiers remain separate states. Counts distinguish document IDs, public states and source-role occurrences. Document amounts are shown individually, never summed into money received, and no latest-payment value is inferred.

History uses the existing EIS snapshot and may omit later changes or current execution status. A publication date is not an independently confirmed payment or lifecycle event. The candidate bound is 5,000 source occurrences per verified procurement/lot/party context. Source context overflow is explicitly marked rather than silently claiming complete history.

Optional import preparation, already applied to the local database:

```sh
backend/.venv/bin/python -m atlas.procurement.contract_history --prepare-index
```

The optional expression index accelerates exact source-procurement-ID lookup. Public request handlers remain read-only. Both features retain the existing publication gate before database access and expose allowlisted fields only.

## Checks

The focused checks cover changed schemas, source/licence/hash rejection before database access, repeated plan-row preservation, future-date boundaries, disjoint pages, literal searches, route bounds, title/lot/party separation, explicit chains, conflicting parents, role-copy preservation, zero/unknown amounts and unavailable records. Opt-in integration checks use the imported official snapshot, including a real amendment chain picked at run time whose document and source-role occurrence counts are checked.

```sh
cd backend
ATLAS_INTEGRATION=1 .venv/bin/python -m pytest tests/test_opportunities.py tests/test_contract_history.py tests/test_procurement.py -q
```
