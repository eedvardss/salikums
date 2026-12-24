# Running Salikums on a server

One Debian 13 server runs everything: PostgreSQL, the API, the website, the data refresh and a weekly
backup. Caddy sits in front with HTTPS and one shared password. Nothing else is reachable from outside.
Sizing: 8 GB of memory works, 16 GB is comfortable; plan for 150 GB of disk (about 50 GB of data, the
rest for the map photo cache and backups).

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
   the first time; a rerun sends only the changes and a new database dump):

   ```bash
   deploy/copy-data.sh root@<server address>
   ```

Until the data has arrived, the site opens but the API answers 503.

`install.sh` can be run again, for example to change the domain. It restarts PostgreSQL, so not while a
backup, refresh or restore is running. After a reboot everything starts by itself.

## Afterwards

| Task | Command (as root on the server) |
| --- | --- |
| Put the newest version live | `/srv/salikums/deploy/update.sh` |
| See whether everything runs | `systemctl status salikums-api salikums-web caddy` |
| Read the logs | `journalctl -u salikums-api -u salikums-web -u salikums-refresh --since today` |
| Back up now | `systemctl start salikums-backup` |
| Restore a backup | `/srv/salikums/deploy/restore-db.sh /var/backups/salikums/<file>.dump` |

Settings live in `/etc/salikums/salikums.env`. They are read by systemd; the code never loads a `.env`
file by itself. Restart the services after a change.

## Data refresh

The timer checks every hour, but only refreshes sources you have approved (see [refresh](refresh.md)):

```bash
cd /srv/salikums/backend
runuser -u salikums -- .venv/bin/python -m atlas.refresh approve sanctions procurement-notices
```

`planning` and `licences-pvd` refuse connections from outside Latvia. Leave them unapproved on a foreign
server, refresh them on a computer in Latvia and rerun `copy-data.sh`. Rerunning replaces the server's
database with the Mac's, so refresh the other sources on the Mac first.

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
