# Person resolution — name-mask-v1

Company relationships come directly from source registration numbers. Matching
source occurrences to one another is a separate, conservative operation.

## Policy

- Preserve source identity (`table:company:row`) and every role/edge.
- Normalize whitespace, NFC and case; preserve accents and token order.
- Correct surname/forename ordering only using explicit structured names with the
  same masked code. Ambiguous structured aliases stay separate.
- Link only a complete name plus the same validated `DDDDDD-*****` partial code.
  A partial code alone, source row ID or empty URI never identifies a person.
- If any nonempty birth months disagree inside a proposed bucket, split the entire
  bucket. A missing-data row cannot bridge contradictory records.
- `YYYY-MM` birth precision and country are kept privately for future review;
  birth/country or name alone cannot form an automatic main-profile link.
- Keep manual source-occurrence separations and invalid evidence out of automatic
  grouping. Store resolution reason and version. Never label a match verified.
- Candidates are a separate collection, with separate pagination; they do not inflate
  company/role counts or appear in the main graph. Known contradictory codes/months
  are excluded even from suggestions.

The same name and partial code can still collide, and changed names/codes can cause
missed links. This policy improves on name-only matching; it is not an official person
identity register. There is no confirmed authoritative global ID in the current input.

## Storage and publication

`atlas_private.person_evidence` contains one row per source occurrence: validated
masked code, month-precision birth field, country fields, source names, normalized
name spellings, selected source anchor, display name, method, reason and version.
Public roles stay in `source_records`; private fields are extracted directly from the
immutable input and never reintroduced to API/MCP raw payloads. Public IDs contain
source references, not hashes of private evidence. Direct SQL access requires backend
credentials; the API provides no arbitrary SQL or private-evidence endpoint.

`atlas_private.person_search_names` holds one narrow row per resolved group and
distinct folded spelling (`resolved_ref`, `search_name`, the whole group's `name` =
min display name, and its folded `sort_name`), so person search and the unified
directory match and rank groups without aggregating evidence per query. It holds no
codes, birth or country fields. It is built from the staged evidence and swapped in
the same transaction as `person_evidence`; statement triggers on `person_evidence`
recompute the touched groups after any later insert, update or delete (rights-request
suppression, `atlas.persons.labels`), so it cannot drift from the evidence.
`python -m atlas.persons.index` rebuilds it (and the triggers) for an existing snapshot.

The backfill command in `backend/README.md` locks against other imports, checks exact
public source payload equality, verifies coverage, builds indexes and publishes in one
transaction. Future full imports publish public and private tables together. A stale
or incomplete source cancels publication. Backend reads use repeatable-read transactions.

## Reviewed corrections

A reversible override can keep a particular source occurrence separate:

```sh
cd backend
.venv/bin/python -m atlas.persons.identity_store PATH/ur_data.db \
  --separate 'officers:COMPANY_NUMBER:SOURCE_ID' --reason 'Reviewed mistaken linkage'
```

Restore automatic resolution with `--clear-separation 'officers:COMPANY_NUMBER:SOURCE_ID'`.
Overrides are stored in `atlas_private.person_separations` and survive reimports.
One separated occurrence cannot lend its structured alias to other records. To split
several mistaken role occurrences, separate each reviewed reference. No automatic or
manual global merge command is provided. Source records and old source-anchor URLs
remain intact; corrections rebuild links rather than deleting history.

## Validation on the current snapshot

- 670,024 named natural-person occurrences belonging to imported companies.
- A person found by one masked code across several companies resolves to one person
  node, with one role edge per source role.
- The most common full name (hundreds of name-matching roles across more than a hundred
  companies) is partitioned into dozens of source/evidence groups (not a certified count
  of real people), with separate insufficient-evidence candidates.
- Tests cover collisions, missing-data bridges, conflicting birth months, ambiguous
  name order, multipart names, diacritics, invalid evidence, reversible overrides,
  pagination, public redaction, shared graph grouping and failed-backfill rollback.
