<div align="center">

<img src="apps/web/public/brand/salikums.svg" width="64" height="64" alt="Salikums">

# Salikums

**Latvia's public company, public-money and property data in one free, readable place.**

Every number shows where it comes from, when it was published and under which licence.
A public website is planned for the near future.

![Next.js 16](https://img.shields.io/badge/Next.js-16-000?logo=nextdotjs)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.11+-009688?logo=fastapi&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-336791?logo=postgresql&logoColor=white)
![MapLibre](https://img.shields.io/badge/MapLibre-GL-396cb2)

<img src="docs/images/company.webp" alt="Company profile with status, registration number, address and a finance card with turnover, profit, assets, employees and a turnover chart" width="900">

</div>

## What it does

A business check in Latvia usually means several paid sites and a few official lookups, though most of that data is public. Salikums puts it together for free: no paywall, no AI verdicts, no proprietary scores. Every value keeps its source, date and licence, every calculation shows its inputs, and only official open data whose licence allows reuse is used.

- **Search** across companies, people, EU projects, procurement, addresses and industries; numbers in any format, and misspelt names still match.
- **Company profiles:** annual reports, industry comparison, people and roles, taxes and wages, procurement, EU funding, licences, trademarks, permits, state aid, sanctions checks and a register timeline.
- **Discovery and rankings:** filter every company by industry, place, turnover and staff, export to CSV, or browse TOP lists.
- **Public money:** procurement, open tenders, bidding history and EU-funded projects.
- **Map:** cadastre, zoning, deals and prices, floods and noise, nature, transport, Rīga city layers, 3D buildings and historical maps.

<table>
<tr>
<td width="50%"><img src="docs/images/map.webp" alt="Map of central Rīga with cadastre parcels, buildings and zoning"></td>
<td width="50%"><img src="docs/images/top.webp" alt="TOP companies by turnover with filters"></td>
</tr>
</table>

## Quick start

Needs Node 22+, Python 3.11+ and PostgreSQL 17.

```bash
./scripts/start-db.sh                     # or: docker compose up -d db
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.lock.txt
backend/.venv/bin/pip install --no-deps -e './backend[test,mcp]'
npm ci

# Company register (about 1.1 GB from data.gov.lv), then run everything
(cd backend && .venv/bin/python -m atlas.companies.build_ur_snapshot)
backend/.venv/bin/atlas-import .runtime/ur-source/SQLite/ur_data.db
backend/.venv/bin/python -m atlas.funding.projects .runtime/ur-source
./scripts/dev.sh                          # original on :3000, Darbgalds on :3001, API on :8100 (/docs)
```

Map layers and other sources are optional; each has its own importer. Runtime data lives in the git-ignored `.runtime/`. Problems? See [troubleshooting](docs/troubleshooting.md).

## Data and refresh

Sources include Uzņēmumu reģistrs, VID, EIS / IUB, CFLA, PTAC, PVD, ZVA, SPRK, VVD, Patentu valde, sanctions lists, VZD, TAPIS, LĢIA, LVĢMC, DAP, VMD, LAD, GEO RĪGA, Rīgas satiksme and CSP. Each importer checks publisher, licence and schema and replaces the previous snapshot only when all pass.

`python -m atlas.refresh` (from `backend/`) runs them in dependency order with time limits, logs, shrink checks and optional alerts; nothing runs on a schedule until a source is approved. See the [refresh runbook](docs/refresh.md), [running it on a server](docs/deployment.md) and [data sources](docs/data-and-imports.md).

## Layout

```text
apps/web/            the original website (Next.js, React 19, MapLibre)
apps/web-darbgalds/  the same website in the Darbgalds design
apps/web-shared/     data loading, logic and components both websites use
backend/atlas/       FastAPI API, MCP server, refresh tool; packages per domain
                     (companies, persons, procurement, funding, registers, jobs,
                     sanctions, addresses, webpresence, maps, core)
backend/tests/       pytest (ATLAS_INTEGRATION=1 for database tests)
scripts/             database, dev server and maintenance scripts
deploy/              server installation, updates, data copy and restore
docs/                architecture, API contract, data sources, runbooks
```

## Development

```bash
(cd backend && uvx ruff check . && .venv/bin/pytest)    # add ATLAS_INTEGRATION=1 for DB tests
npm run typecheck && npm test && npm run format:check     # both websites
```

Ruff enforces small, single-purpose functions; modules never use each other's private names; unknown values are never shown as zero. More in [architecture](docs/architecture.md), the [API contract](docs/api-contract.md) and the [module map](docs/module-map.md).

## Status and licence

Runs locally today; a public website is planned for the near future, followed by a read-only public API with bulk downloads, watchlists with change alerts, and the Estonian and Lithuanian registers.

Code: source-available, all rights reserved — you may read it, not reuse it (see [LICENSE](LICENSE)). Data belongs to its publishers; the app shows each source's licence (mostly CC0 and CC BY 4.0) next to its data.
