<div align="center">

<img src="apps/web/public/brand/salikums.svg" width="64" height="64" alt="Salikums">

# Salikums

**Latvia's public company, public-money and property data in one free, readable place.**

Every number shows where it comes from, when it was published and under which licence.

![Next.js 16](https://img.shields.io/badge/Next.js-16-000?logo=nextdotjs)
![React 19](https://img.shields.io/badge/React-19-149eca?logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.11+-009688?logo=fastapi&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-336791?logo=postgresql&logoColor=white)
![MapLibre](https://img.shields.io/badge/MapLibre-GL-396cb2)

[Features](#features) · [Quick start](#quick-start) · [Data sources](#data-sources) · [Project layout](#project-layout) · [Docs](#documentation)

<img src="docs/images/company.webp" alt="Company profile: header with status, registration number and address, and the finance card with turnover, profit, assets, employees, estimated wage and a turnover chart" width="900">

</div>

## Why

A business check in Latvia usually means several paid sites and a few official lookups. Most of what those sites sell is public data. Salikums puts it together for free, and stays free: no paywall, no AI verdicts, no proprietary scores.

- **Sourced.** Every value keeps its source, date and licence.
- **Explained.** Calculations show their formula and inputs ("Kā aprēķināts").
- **Factual.** Signals and estimates are labelled as such; judgement stays with the reader.
- **Legal first.** Only official open data whose licence allows reuse. Sources that need an account, a key or permission are listed in [blocked sources](docs/research/blocked-data-sources.md) and not used.

## Features

| | |
|---|---|
| **Company profile** | Status, VAT, address, website and phone, full annual reports with a Sankey view, highlights, an Altman Z″ estimate, industry comparison, people and roles, taxes, wages, procurement, EU funding, licences, trademarks, environmental permits, state aid, sanctions checks and a register timeline. Print or save as PDF. |
| **Discovery and rankings** | Filter all companies by industry, municipality, turnover, staff and year, then export to CSV. TOP lists by turnover, profit, staff, assets or equity. Check a list of up to 50 companies at once. |
| **Public money** | Procurement search, open tenders with deadlines, bidding history per company, and CFLA EU-funded projects. |
| **Map** | Cadastre parcels and buildings, zoning and restrictions, deals and price map, floods and noise, nature, farm fields, transport, Rīga city layers, 3D buildings and a time machine of historical maps. Click any property for its value, deals, risks and restrictions. |

<table>
<tr>
<td width="50%"><img src="docs/images/map.webp" alt="Map of central Rīga with cadastre parcels, buildings and zoning, and the layers panel"></td>
<td width="50%"><img src="docs/images/top.webp" alt="TOP companies by 2025 turnover, with filters for indicator, year, status, industry and municipality"></td>
</tr>
<tr>
<td align="center"><sub>Map: parcels, buildings and zoning in Rīga</sub></td>
<td align="center"><sub>TOP companies by turnover</sub></td>
</tr>
</table>

## Quick start

Requirements: **Node 22+**, **Python 3.11+**, **PostgreSQL 17** (native, or Docker Compose with PostGIS).

```bash
# 1. Database on 127.0.0.1:55432 (choose one)
./scripts/start-db.sh            # native PostgreSQL 17 (brew install postgresql@17)
docker compose up -d db          # or PostGIS in Docker

# 2. Backend
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.lock.txt
backend/.venv/bin/pip install --no-deps -e './backend[test,mcp]'

# 3. Frontend
(cd apps/web && npm ci)

# 4. Import the base company snapshot, then run everything
backend/.venv/bin/atlas-import <path-to>/ur_data.db
./scripts/dev.sh
```

| | |
|---|---|
| Website | http://127.0.0.1:3000 |
| API docs | http://127.0.0.1:8100/docs |
| Health | http://127.0.0.1:8100/api/v1/health |

Services bind to loopback only. Logs and runtime files live in the git-ignored `.runtime/`. Database credentials are for local development; set `DATABASE_URL` and `API_URL` for anything else (see `.env.example`).

<details>
<summary><b>Troubleshooting</b></summary>

- **PostgreSQL stops with "postmaster became multithreaded during startup"** (seen after macOS updates): it needs a locale; `start-db.sh` now sets `LC_ALL=en_US.UTF-8` itself.
- **Your database lives in another folder:** run `PG_DATA=/path/to/cluster ./scripts/start-db.sh`, or symlink `.runtime/postgres` to it. Without one, the script warns and creates a new, empty cluster.
- **Port already in use:** `dev.sh` never stops other processes. Stop the one on port 3000 or 8100 first.
- **Using Docker for the database:** run `python3 scripts/dev.py` after the import instead of `dev.sh`.
- **Map layers say "nav importēti":** run that source's importer (below). Layers stay hidden until their data has been imported.

</details>

## Data sources

Each source has its own importer. An import validates the publisher, licence and schema, and replaces the previous snapshot only when everything checks out. Nothing runs on a schedule; refreshes are run by hand.

| Area | Sources |
|---|---|
| Companies and people | Uzņēmumu reģistrs (UR), VID taxes and wages, BIS and LMB professional registers |
| Public money | EIS / IUB procurement, CFLA EU funding, FM de minimis, LAD support |
| Licences and records | PTAC, PVD, ZVA, SPRK, VVD environmental permits, Patentu valde trademarks and patents, sanctions lists |
| Property and map | VZD cadastre and deals, TAPIS planning, LĢIA relief and imagery, LVĢMC floods and noise, DAP nature, VMD forests, LAD fields, GEO RĪGA, Rīgas satiksme |
| Labour market | CSP vacancies |

Typical refresh commands (run from `backend/`):

```bash
.venv/bin/python -m atlas.import_licences ptac
.venv/bin/python -m atlas.import_georiga
.venv/bin/python -m atlas.import_procurement_notices
.venv/bin/python -m atlas.funding ../saraksts-lv/csv
```

Every importer, its checks and its limits are described in [Data sources and imports](docs/data-and-imports.md) and the [source inventory](docs/research/source-inventory.md).

## Project layout

```text
apps/web/          Next.js 16 app (React 19, MapLibre): pages in app/, UI in components/, logic in lib/
backend/atlas/     FastAPI API, importers and MCP server (Python 3.11+, psycopg, Shapely, Pillow)
backend/tests/     pytest suite (ATLAS_INTEGRATION=1 for database tests)
scripts/           start-db.sh, dev.sh / dev.py and data-maintenance scripts
docs/              architecture, API contract, decisions, research and reviews
.runtime/          local database, caches, tiles and logs (git-ignored)
```

How it fits together: importers write validated snapshots to PostgreSQL. The API reads them, and the web app renders server-side pages from the API. Map layers are served as local raster or vector tiles, so normal browsing makes no requests to the original sources.

## Development

```bash
(cd backend && .venv/bin/pytest)                          # backend unit tests
(cd backend && ATLAS_INTEGRATION=1 .venv/bin/pytest)      # with the database
(cd apps/web && node --experimental-strip-types --test lib/*.test.mjs tests/*.test.mjs)
(cd apps/web && npm run build)
```

**MCP:** `backend/.venv/bin/atlas-mcp` exposes read-only tools over stdio, using the same service functions as the REST API. It offers no SQL and no writes.

## Documentation

| | |
|---|---|
| [Architecture](docs/architecture.md) | How the parts fit together |
| [API contract](docs/api-contract.md) | REST endpoints and response shapes |
| [Data sources and imports](docs/data-and-imports.md) | Every importer in detail |
| [UI decisions](docs/ui-decisions.md) | Agreed designs, colour tokens, the company header |
| [Public release](docs/public-release.md) | What has to be in place before going public |
| [TODO](docs/TODO.md) | Open work, deferred features and the refresh-schedule review |
| [Development notes](docs/DEVELOPMENT_NOTES.md) | Day-by-day history and decisions |

## Status

Salikums runs locally and is not yet public. Before launch it still needs a registered operating entity, hosting, and a legal review of person pages. A company-only mode (`ATLAS_PUBLIC_MODE`) hides all person data.

**Planned:** a public read-only API with bulk downloads, watchlists and change alerts, and Estonian and Lithuanian registers.

## Licence

**Proprietary — all rights reserved.** See [LICENSE](LICENSE). The data belongs to its publishers: each source's licence (mostly CC0 and CC BY 4.0) is shown next to its data in the app and on its `/sources` page.
