# Running Salikums on a server

One Debian 13 server runs everything: PostgreSQL, the API, the website, the data refresh and a weekly
backup. Caddy sits in front with HTTPS and one shared password. Nothing else is reachable from outside.
If you like, the same server also runs the second design, Darbgalds, on
[its own address](#the-second-design-darbgalds).

Sizing: 8 GB of memory works, 16 GB is comfortable; plan for 150 GB of disk (about 50 GB of data, the rest
for the map photo cache and backups). Darbgalds adds little: about 150–200 MB of memory while running and
0.5 GB of disk. Updates need the most: building a website takes about 1.6 GB for a short while (measured
with 4 processor cores and an empty database).

## First installation

1. Order a server with **Debian 13** and your SSH key, and point a domain (an `A` record) at its address.
2. On the server, as root:

   ```bash
   apt-get update && apt-get install -y git
   git clone https://github.com/eedvardss/salikums.git /tmp/salikums
   /tmp/salikums/deploy/install.sh atlas.example.com
   ```

   It prints the website login once. Store it in a password manager.
3. On the Mac, with the local database running and no refresh in progress, copy the data (about 45 GB
   the first time; a rerun sends only the changes and a new database dump). Rerun it only until automatic
   updates are on, because it replaces the server's data with the Mac's:

   ```bash
   deploy/copy-data.sh root@<server address>
   ```

Until the data has arrived, the site opens but the API answers 503.

`install.sh` can be run again, for example to change the domain. Always name every address that should run:
one that is left out is switched off. The login stays the same. It restarts PostgreSQL, so not while a
backup, refresh or restore is running. After a reboot everything starts by itself.

## The second design (Darbgalds)

Both designs show the same data: they share the API, the database and the login. Each has its own address.
To add Darbgalds, now or later:

1. Point a second domain or subdomain (an `A` record) at the same server.
2. On the server, as root, name both addresses, the original design first:

   ```bash
   /srv/salikums/deploy/install.sh atlas.example.com darbgalds.example.com
   ```

On a new server, use the same two addresses in the first installation. The footer of each site then links to
the other one. A browser asks for the password once per address; it is the same login on both.

To drop Darbgalds, run the command again with the first address only. That stops it and removes the links;
the original site, the data and the login stay. Then delete its `A` record.

## Afterwards

| Task | Command (as root on the server) |
| --- | --- |
| Put the newest version live | `/srv/salikums/deploy/update.sh` |
| See whether everything runs | `systemctl status salikums-api 'salikums-web*' caddy` |
| Read the logs | `journalctl -u salikums-api -u 'salikums-web*' -u salikums-refresh --since today` |
| Back up now | `systemctl start salikums-backup` |
| Restore a backup | `/srv/salikums/deploy/restore-db.sh /var/backups/salikums/<file>.dump` |

`update.sh` updates both websites, one after the other, so one build at a time needs memory. If the build of
Darbgalds fails, the original site is already live in its new version; Darbgalds keeps its previous one, or
stays unavailable if it was never built. Fix the cause and run `update.sh` again.

Settings live in `/etc/salikums/salikums.env`. They are read by systemd; the code never loads a `.env`
file by itself. Restart the services after a change; the websites' own addresses are set by `install.sh`.

## Data refresh

The timer checks every hour, but only refreshes sources approved on the server itself. Approvals are kept
in `.runtime/refresh/approved.json` and are never copied from another computer (see [refresh](refresh.md)).

### Switch on automatic updates

Do this once, after the data has arrived and the site works. As root on the server:

```bash
cd /srv/salikums/backend
runuser -u salikums -- .venv/bin/python -m atlas.refresh approve \
  ur-snapshot ur-register funding funding-indicators opportunities \
  licences-ptac licences-vid licences-zva licences-sprk register-facts sanctions ip-rights \
  environment-permits vacancies bis-professionals professional-lmb professional-lad \
  procurement-notices procurement-awards catalogue-orders deminimis lad-support bis-construction \
  cadastre nature-environment nature-vectors environment-vectors noise noise-partitions floods \
  forest forest-stands property-deals property-index map-prices map-summaries \
  georiga georiga-3d-lod2 georiga-3d-lod1 georiga-3d-dtm \
  parcel-lockers map-mobility map-departures address-register
runuser -u salikums -- .venv/bin/python -m atlas.refresh list
```

These are all 44 sources that worked on 24 December 2026 and answer from abroad. The run history comes
along with the copied data, so each source runs when its own cadence is up, not all at once. To stop one,
use `revoke` instead of `approve`.

**From then on, do not run `copy-data.sh` again.** It replaces the server's whole database and overwrites
newer map files with the older ones from the Mac.

### Left out: failing at the publisher

`environment-emissions`, `csp-vacancies` and `csp-employer-links` (reasons in [refresh](refresh.md)). Try
them now and then, and approve them once they succeed:

```bash
cd /srv/salikums/backend
set -a; . /etc/salikums/salikums.env; set +a
runuser -u salikums -- .venv/bin/python -m atlas.refresh run csp-vacancies csp-employer-links \
  && runuser -u salikums -- .venv/bin/python -m atlas.refresh approve csp-vacancies csp-employer-links
```

### Only from a computer in Latvia

`planning` and `licences-pvd` refuse connections from outside Latvia. On a server abroad leave them
unapproved, and about once a week run the commands below from the project folder on a computer in Latvia,
with the same version of the code as the server. They change only these two sources; everything else on the server stays as it is.

`planning` is a folder of map files. Refresh it, then send the tiles first, the map data second and the
"ready" markers last, the order the importer itself uses. If the refresh fails, nothing is sent:

```bash
(cd backend && .venv/bin/python -m atlas.refresh run planning) && (
  cd .runtime
  send() {
    rsync -rtz --rsync-path='cd /srv/salikums && runuser -u salikums -- rsync' "$@" \
      planning-vectors/ 'root@<server address>:/srv/salikums/.runtime/planning-vectors/'
  }
  send --include='*-tiles/***' --exclude='*' &&
  send --exclude='*.*.sqlite' --include='*.sqlite' --exclude='*' &&
  send --include='*.ready.json' --exclude='*'
)
```

`licences-pvd` lives in the database. Run its importer here, but let it write to the server's database
through an SSH tunnel, which closes by itself. It replaces only PVD's own records, in one transaction; if
anything fails, the server keeps the previous ones:

```bash
ssh -f -o ExitOnForwardFailure=yes -L 55433:127.0.0.1:5432 'root@<server address>' sleep 120
DATABASE_URL="$(ssh 'root@<server address>' "sed -n 's/^DATABASE_URL=//p' /etc/salikums/salikums.env" \
  | sed 's/:5432/:55433/')" PYTHONPATH=backend backend/.venv/bin/python -m atlas.registers.import_licences pvd
```

## Backups

Every Sunday at 03:30 the database is dumped to `/var/backups/salikums`, checked, and the newest four are
kept. A backup on the same server does not survive losing that server, so copy the newest one home:

```bash
rsync -a root@<server address>:/var/backups/salikums/ ~/Salikums-backups/
```

Map files are not in the backup: they can be imported again, and the Mac holds the originals.

## Before making it public

The password is what allows `ATLAS_PUBLIC_MODE=false`, which shows personal data. Before removing it, set
public mode on and run `python3 scripts/check_public_release.py`.
