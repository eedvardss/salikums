# Running Salikums on a server

One Debian 13 server runs everything: PostgreSQL, the API, the website, the data refresh and a weekly
backup. Caddy sits in front with HTTPS and a login page that asks for a password. Nothing else is reachable from outside; see
[Security](#security).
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

   It prints the website password once. Store it in a password manager.
3. On the Mac, with the local database running and no refresh in progress, copy the data (about 45 GB
   the first time; a rerun sends only the changes and a new database dump). Rerun it only until automatic
   updates are on, because it replaces the server's data with the Mac's:

   ```bash
   deploy/copy-data.sh root@<server address>
   ```

Point the `A` record straight at the server, without a proxy or CDN in between (at Cloudflare: "DNS only"). Behind
a proxy every visitor would have the proxy's address: a few wrong passwords by one person would hold up
everyone, and the proxy could read all traffic, the password included.

Until the data has arrived, the site opens but the API answers 503.

Before the installer switches password logins off, your SSH key must be on the server; it stops otherwise. Keep
the first connection open until a second one works.

`install.sh` can be run again, for example to change the domain. Always name every address that should run:
one that is left out is switched off. The passwords stay the same. It restarts PostgreSQL, so not while a
backup, refresh or restore is running. After a reboot everything starts by itself.

## The second design (Darbgalds)

Both designs show the same data: they share the API, the database and the login. Each has its own address.
To add Darbgalds, now or later:

1. Point a second domain or subdomain (an `A` record) at the same server.
2. On the server, as root, name both addresses, the original design first:

   ```bash
   /opt/salikums/deploy/install.sh atlas.example.com darbgalds.example.com
   ```

   With only one domain, give Darbgalds the same name on another port instead; the installer opens that port
   in the firewall: `install.sh atlas.example.com atlas.example.com:8443`.

On a new server, use the same two addresses in the first installation. The footer of each site then links to
the other one. Each site has a login page in its own design. The passwords are the same on both, but a visitor logs
in on each address separately (once for two sites that differ only in the port).

### Change to another domain

Point the new `A` record(s) at the server, then run the same command with the new address(es). It gets new
certificates and corrects the links between the sites; the data and the passwords stay, and the old addresses stop
working. If Darbgalds had its own port before, close it: `ufw delete allow 8443/tcp`.

### Drop the second design

To drop Darbgalds, run the command again with the first address only. That stops it and removes the links;
the original site, the data and the passwords stay. Then delete its `A` record.

## Afterwards

| Task | Command (as root on the server) |
| --- | --- |
| Put the newest version live | `/opt/salikums/deploy/update.sh` |
| See whether everything runs | `systemctl status salikums-login salikums-api 'salikums-web*' caddy` |
| Read the logs | `journalctl -u salikums-login -u salikums-api -u 'salikums-web*' -u salikums-refresh --since today` |
| Add a website password, or change it | `/opt/salikums/deploy/site-password.sh set cv` |
| Switch a website password off | `/opt/salikums/deploy/site-password.sh remove cv` |
| Show the names of the passwords | `/opt/salikums/deploy/site-password.sh list` |
| Back up now | `systemctl start salikums-backup` |
| Change the website password | `read -rsp 'New password: ' p && sed -i "s#^SITE_PASSWORD_HASH=.*#SITE_PASSWORD_HASH=$(caddy hash-password <<< "$p")#" /etc/salikums/caddy.env && systemctl restart caddy` |
| Restore a backup | `/opt/salikums/deploy/restore-db.sh /var/backups/salikums/<file>.dump` |

`update.sh` updates both websites, one after the other, so one build at a time needs memory. If the build of
Darbgalds fails, the original site is already live in its new version; Darbgalds keeps its previous one, or
stays unavailable if it was never built. Fix the cause and run `update.sh` again.

Settings live in `/etc/salikums/salikums.env`. They are read by systemd; the code never loads a `.env`
file by itself. Restart the services after a change; the websites' own addresses are set by `install.sh`.
Everything in `deploy/etc` is copied to `/etc` by each update, so change it in the repository, not on the server.

## Website passwords

The login page asks only for a password. There can be several, each with a name, so one can be handed out and
switched off later without touching the others: `owner` for yourself, `cv` for a link in a CV. The names are only for
you; visitors never see them. All passwords open the same site.

`set` asks for the new password, or makes one up when you just press Enter. Changing or removing a password signs out
everyone who used it, at once, and nobody else. A visitor stays logged in for 30 days in the same browser, or until
"Iziet" in the footer. If somebody may have copied a browser's cookie, change that password: logging out only
forgets the cookie in that one browser.

After eight wrong passwords an address gets one more try a minute, an IPv6 network counts as one address, and all
visitors together get one try every five seconds once 60 have failed. Nobody who is already logged in notices. So
somebody guessing from very many networks at once can delay new logins until they stop, but not open the site.
`journalctl -u salikums-login` shows which password was used and which addresses were refused.

How it works: Caddy asks a small service (`login/`, Python's standard library only) before every request, and passes
it on only after a yes. The service runs from `/opt/salikums`, so neither website can open the door by mistake. If it
is not running, everything stays closed. Only `/login`, the few files under `/login/` and `/logout` are open. The
passwords are in `/etc/salikums/site-passwords`, as hashes.

The two pictures are drawn from public registers by `scripts/draw_login_pictures.py`.

### Moving over from the browser's password pop-up

A server installed before the login page moves over with an ordinary update: `/opt/salikums/deploy/update.sh`. The
password stays the same and is now called `owner`; the user name is gone. Everyone logs in once more. Afterwards:

1. Open the site in a private window and log in.
2. Add the password to share: `/opt/salikums/deploy/site-password.sh set cv`.

To go back to the pop-up, undo the change in GitHub and update again:

```bash
git revert --no-edit <first commit>^..<last commit> && git push    # on the Mac, on main
/opt/salikums/deploy/update.sh                                     # on the server
systemctl disable --now salikums-login
rm /etc/systemd/system/salikums-login.service
```

The old user name and password work again as they were, because their two lines are still in
`/etc/salikums/caddy.env`. A server that started with the login page has no such lines; add them before going back:

```bash
read -rsp 'Password for the pop-up: ' p
printf 'SITE_USER=salikums\nSITE_PASSWORD_HASH=%s\n' "$(caddy hash-password <<< "$p")" >> /etc/salikums/caddy.env
```

Once the login page has proved itself, delete those two lines: `sed -i '/^SITE_/{/_ADDRESS=/!d}' /etc/salikums/caddy.env`.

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
  parcel-lockers map-mobility map-departures address-register heating-arrears
runuser -u salikums -- .venv/bin/python -m atlas.refresh list
```

These are the 45 sources that work and answer from abroad (checked on 24 December 2026, `heating-arrears` on
30 December). The run history comes
along with the copied data, so each source runs when its own cadence is up, not all at once. To stop one,
use `revoke` instead of `approve`.

**From then on, do not run `copy-data.sh` again.** It replaces the server's whole database and overwrites
newer map files with the older ones from the Mac.

### Left out: failing at the publisher

`environment-emissions`, `csp-vacancies` and `csp-employer-links` (reasons in [refresh](refresh.md)). Try
them now and then, and approve them once they succeed:

```bash
cd /srv/salikums/backend
set -a; . /etc/salikums/salikums.env; . /etc/salikums/database.env; set +a
runuser -u salikums -- .venv/bin/python -m atlas.refresh run csp-vacancies csp-employer-links \
  && runuser -u salikums -- .venv/bin/python -m atlas.refresh approve csp-vacancies csp-employer-links
```

### Only from a computer in Latvia

`planning` and `licences-pvd` refuse connections from outside Latvia. On a server abroad leave them
unapproved. A Mac in Latvia refreshes them once a week and sends them to the server, with the same version of
the code as the server and SSH key access to it. From the project folder:

```bash
backend/.venv/bin/python deploy/weekly_from_latvia.py install root@<server address>
```

This makes two SSH keys that can do nothing but this job, gives them to the server, and adds a launchd agent. The
agent looks once a day, and after each login, whether the last success is a week old. So a week missed while the
Mac was asleep or off is caught up, and a failure is tried again the next day. A failure also shows a macOS
notification. The log is `.runtime/weekly-latvia/job.log`, and the date of the file `last-success` next to it is
the last complete run. Use `run` instead of `install` to update right now, and `uninstall` to stop.

It changes only these two sources; everything else on the server stays as it is:

- `planning` is a folder of map files. It is refreshed on the Mac, then the tiles are sent first, the map data
  second and the "ready" markers last, the order the importer itself uses. If the refresh fails, nothing is
  sent.
- `licences-pvd` lives in the database. Its importer runs on the Mac but writes to the server's database
  through an SSH tunnel. It replaces only PVD's own records, in one transaction; if anything fails, the server
  keeps the previous ones.

It also brings the backups home, see below.

## Backups

Every Sunday at 03:30 the database is dumped to `/var/backups/salikums`, checked, and the newest four are
kept. A backup on the same server does not survive losing that server, so the Mac's weekly job copies them to
`~/Salikums-backups`, one for each of the last four weeks. The Mac fetches them; the server cannot reach the
copies. A copy is never replaced, and one week brings at most one new dump, so false dumps from a hacked server
would need four weeks to push out the good ones.

Map files are not in the backup: they can be imported again, and the Mac holds the originals.

## Security

The settings are in `deploy/etc`, and `install.sh` and `update.sh` put them in place.

| Part | What is set |
| --- | --- |
| SSH | Keys only, three accounts, modern ciphers, three tries, no forwarding. root is for the owner. The weekly job has two accounts of its own: one writes the planning maps and changes PVD's licences, the other reads the backups. |
| Firewall | Everything inbound is refused over IPv4 and IPv6, except SSH and the web ports. PostgreSQL, the API and Next.js listen on this server only. |
| Repeated failed logins | The login page slows down guessing by address and for everyone together. fail2ban blocks an address after 4 failed SSH logins, for an hour and longer each time, and after 40 refused website logins within ten minutes, for half an hour and never for SSH. If you lock yourself out: `fail2ban-client unban <address>` from another connection or the provider's console. |
| Websites | HTTPS only, the login page in front of everything (see [Website passwords](#website-passwords)), sessions in a signed cookie that only this host gets, a Content-Security-Policy that allows only this server, read-only requests, limits on size and time. |
| Code | `/srv/salikums` belongs to an account that only builds. The services cannot change it, and root runs scripts only from its own copy, `/opt/salikums`. Whatever is on `main` in GitHub goes live with the next update, so protect that account with two-factor login. |
| Services | The API and the websites have separate accounts. Each service runs without any privileges, sees the system read-only and only its own processes, and has a memory limit: `systemd-analyze security 'salikums-*'`. |
| Database | Only the refresh knows a password and can change data. The API and the backup can only read; the weekly job can change only PVD's records (`deploy/database-roles.sql`). |
| Updates | Security updates install every night, also for Node.js and Caddy, whose sources may provide nothing else. When one needs a restart, the server restarts at 04:05 or 05:05, unless a refresh or backup is running. |
| Logs | 60 days in the system log and two weeks of web requests, without search text or passwords. |
| Disk | Nothing is refreshed with less than 25 GB free. |

After changing SSH or firewall settings, always try a new connection before you close the old one. This undoes a
mistake by itself after ten minutes; stop `undo.timer` once the new connection works:

```bash
cp -a /etc/ssh/sshd_config.d /root/sshd_config.d.before
systemd-run --unit=undo --on-active=10min sh -c \
  'rm -r /etc/ssh/sshd_config.d; cp -a /root/sshd_config.d.before /etc/ssh/sshd_config.d; systemctl restart ssh; ufw disable'
```

Browsers remember for a year that these addresses are HTTPS only (`Strict-Transport-Security` in the
`Caddyfile`). It covers just these addresses, not the rest of the domain. While only trying out an address, set a
shorter time.

## Before making it public

The password is what allows `ATLAS_PUBLIC_MODE=false`, which shows personal data. Before removing it, set
public mode on and run `python3 scripts/check_public_release.py`.
