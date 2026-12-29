#!/usr/bin/env python3
"""The Mac's weekly job: refresh the sources that only answer inside Latvia, send them to the server and
bring the server's newest backups home.

    backend/.venv/bin/python deploy/weekly_from_latvia.py run root@<server>      # now
    backend/.venv/bin/python deploy/weekly_from_latvia.py install root@<server>  # every week from now on
    backend/.venv/bin/python deploy/weekly_from_latvia.py uninstall

``install`` adds a launchd agent that looks once a day, and after each login, whether the last success
is a week old. So a week missed while the Mac was off or asleep is caught up, and a failure is tried
again the next day. A failure also shows a macOS notification. Everything is in .runtime/weekly-latvia/.
It also makes two SSH keys for the job and gives them to the server, which is the only step that needs root
there. Each key can do one thing (deploy/etc/ssh/sshd_config.d/10-salikums.conf).

It is Python, not a shell script, because macOS lets a background job read ~/Documents only when the
program that launchd starts has that permission.
"""

import argparse
import os
import plistlib
import re
import socket
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
STATE = RUNTIME / "weekly-latvia"
LAST_SUCCESS = STATE / "last-success"
LOG = STATE / "job.log"
LABEL = "salikums.weekly-latvia"
AGENT = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
# A little under a week, so the weekly run does not drift a day later each time.
WEEK = 6.5 * 24 * 3600
TUNNEL_PORT = 55433
SENDER, READER = "salikums-sync", "salikums-backup"  # accounts on the server
BACKUPS = Path.home() / "Salikums-backups"
KEEP = 4


def key(account):
    return Path.home() / ".ssh" / account


def ssh(account):
    options = ["BatchMode=yes", "ConnectTimeout=20", "IdentitiesOnly=yes", "ControlPath=none"]
    return ["ssh", "-i", str(key(account)), *(x for o in options for x in ("-o", o))]


def at(account, server):
    return f"{account}@{server.rpartition('@')[2]}"


def send_planning(server):
    """Tiles first, map data second, "ready" markers last: the order the importer itself uses."""
    folder = RUNTIME / "planning-vectors"
    for file in [*folder.glob("*.sqlite"), *folder.glob("*.ready.json")]:
        file.chmod(0o644)  # public map data; on the server another account reads it
    for filters in (
        ["--include=*-tiles/***", "--exclude=*"],
        ["--exclude=*.*.sqlite", "--include=*.sqlite", "--exclude=*"],
        ["--include=*.ready.json", "--exclude=*"],
    ):
        subprocess.run(
            ["rsync", "-rtz", "-e", " ".join(ssh(SENDER)), *filters]
            + [f"{folder}/", f"{at(SENDER, server)}:/"],
            check=True,
        )


def import_pvd_licences(server):
    """Run the importer here, writing to the server's database through an SSH tunnel.

    There is no password: PostgreSQL recognises the account at the other end of the tunnel.
    """
    target = f"{TUNNEL_PORT}:/var/run/postgresql/.s.PGSQL.5432"
    options = ["-N", "-o", "ExitOnForwardFailure=yes", "-L", f"127.0.0.1:{target}"]
    tunnel = subprocess.Popen([*ssh(SENDER), *options, at(SENDER, server)])
    try:
        wait_for_tunnel(tunnel)
        subprocess.run(
            [sys.executable, "-m", "atlas.registers.import_licences", "pvd"],
            check=True,
            cwd=ROOT,
            env={
                **os.environ,
                "PYTHONPATH": str(ROOT / "backend"),
                "DATABASE_URL": f"postgresql+psycopg://{SENDER}@127.0.0.1:{TUNNEL_PORT}/atlas",
            },
        )
    finally:
        tunnel.terminate()
        tunnel.wait()


def wait_for_tunnel(tunnel):
    for _ in range(60):
        if tunnel.poll() is not None:
            raise OSError("the SSH tunnel did not open")
        try:
            socket.create_connection(("127.0.0.1", TUNNEL_PORT), timeout=1).close()
            return
        except OSError:
            time.sleep(0.5)
    raise OSError("the SSH tunnel did not open in time")


def week(dump):
    """(year, week) of a dump called atlas-2027-01-03-0330.dump."""
    return datetime.strptime(dump[6:16], "%Y-%m-%d").isocalendar()[:2]


def fetch_backups(server):
    """Copy this week's dump here, and keep the last four weeks.

    A hacked server could offer false dumps. So one that is here is never replaced, a week gets only one, and
    dates in the future are refused: false ones would need four weeks to push out the good ones.
    """
    os.umask(0o077)
    BACKUPS.mkdir(exist_ok=True)
    rsync = ["rsync", "-t", "-e", " ".join(ssh(READER))]
    source = at(READER, server) + ":/"
    listing = subprocess.run(
        [*rsync, "--list-only", source], check=True, capture_output=True, text=True
    ).stdout
    offered = re.findall(r"\batlas-\d{4}-\d\d-\d\d-\d{4}\.dump$", listing, re.MULTILINE)
    this_week = date.today().isocalendar()[:2]
    if not offered or week(max(offered)) > this_week:
        raise OSError("the server has no backup, or one from the future")
    here = {week(dump.name) for dump in BACKUPS.glob("atlas-*.dump")}
    newest = max(offered)
    if week(newest) not in here:
        partial = BACKUPS / "incoming"
        subprocess.run([*rsync, source + newest, partial], check=True)
        # A dump that cannot be listed cannot be restored.
        subprocess.run(["pg_restore", "--list", partial], check=True, stdout=subprocess.DEVNULL)
        partial.rename(BACKUPS / newest)
    for old in sorted(BACKUPS.glob("atlas-*.dump"))[:-KEEP]:
        old.unlink()
    # The backup runs every Sunday night; a server that stopped making them must not go unnoticed.
    if date.today() - datetime.strptime(newest[6:16], "%Y-%m-%d").date() > timedelta(days=8):
        raise OSError("the newest backup on the server is over a week old")


def refresh_planning(server):
    subprocess.run(
        [sys.executable, "-m", "atlas.refresh", "run", "planning"], check=True, cwd=ROOT / "backend"
    )
    send_planning(server)


def notify(message):
    script = f'display notification "{message}" with title "Salikums" sound name "Basso"'
    subprocess.run(["osascript", "-e", script], check=False)


def run(server, if_due):
    if if_due and LAST_SUCCESS.exists() and time.time() - LAST_SUCCESS.stat().st_mtime < WEEK:
        return 0
    STATE.mkdir(parents=True, exist_ok=True)
    print(f"{time.strftime('%Y-%m-%d %H:%M')} started", flush=True)
    failed = []
    # One failing step must not hold back the others.
    for name, step in (
        ("planning", refresh_planning),
        ("licences-pvd", import_pvd_licences),
        ("backups", fetch_backups),
    ):
        try:
            step(server)
            print(f"{name}: done", flush=True)
        except (subprocess.CalledProcessError, OSError) as error:
            # Only the exit code: the command itself could name the server.
            print(f"{name}: FAILED ({getattr(error, 'returncode', error)})", flush=True)
            failed.append(name)
    print(f"{time.strftime('%Y-%m-%d %H:%M')} {'FAILED' if failed else 'finished'}", flush=True)
    if failed:
        notify(f"Weekly update failed: {', '.join(failed)}. See .runtime/weekly-latvia/job.log")
        return 1
    LAST_SUCCESS.touch()
    return 0


def uninstall():
    subprocess.run(
        ["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], check=False, capture_output=True
    )
    AGENT.unlink(missing_ok=True)


def allow_keys(server):
    """Make the job's two keys, if there are none yet, and put their public halves on the server."""
    for account in (SENDER, READER):
        if not key(account).exists():
            comment = ["-C", f"{account} weekly job"]
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", *comment, "-f", key(account)],
                check=True,
            )
        subprocess.run(
            ["ssh", server, f"cat > /etc/ssh/salikums-keys/{account}"],
            check=True,
            input=key(account).with_suffix(".pub").read_bytes(),
        )


def install(server):
    uninstall()
    allow_keys(server)
    STATE.mkdir(parents=True, exist_ok=True)
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    # sys.executable keeps the project's own packages; pg_restore checks the backups.
    job = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, str(Path(__file__).resolve())]
        + ["run", server, "--if-due"],
        "EnvironmentVariables": {
            "PATH": "/opt/homebrew/opt/postgresql@17/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        },
        "RunAtLoad": True,
        "StartCalendarInterval": {"Hour": 12, "Minute": 0},
        "StandardOutPath": str(LOG),
        "StandardErrorPath": str(LOG),
        "ProcessType": "Background",
    }
    AGENT.write_bytes(plistlib.dumps(job))
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(AGENT)], check=True)
    print(f"Installed; the first run starts now if one is due. Log: {LOG}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    now = commands.add_parser("run", help="refresh and send now")
    now.add_argument("server")
    now.add_argument("--if-due", action="store_true", help="only if the last success is a week old")
    commands.add_parser("install", help="run every week from now on").add_argument("server")
    commands.add_parser("uninstall", help="stop the weekly runs")
    args = parser.parse_args()
    if args.command == "run":
        return run(args.server, args.if_due)
    if args.command == "install":
        install(args.server)
    else:
        uninstall()
    return 0


if __name__ == "__main__":
    sys.exit(main())
