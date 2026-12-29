#!/usr/bin/env python3
"""Refresh the sources that only answer inside Latvia on this Mac and send them to the server.

    backend/.venv/bin/python deploy/weekly_from_latvia.py run root@<server>      # now
    backend/.venv/bin/python deploy/weekly_from_latvia.py install root@<server>  # every week from now on
    backend/.venv/bin/python deploy/weekly_from_latvia.py uninstall

``install`` adds a launchd agent that looks once a day, and after each login, whether the last success
is a week old. So a week missed while the Mac was off or asleep is caught up, and a failure is tried
again the next day. A failure also shows a macOS notification. Everything is in .runtime/weekly-latvia/.

It is Python, not a shell script, because macOS lets a background job read ~/Documents only when the
program that launchd starts has that permission.
"""

import argparse
import os
import plistlib
import subprocess
import sys
import time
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
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20"]
TUNNEL_PORT = 55433


def send_planning(server):
    """Tiles first, map data second, "ready" markers last: the order the importer itself uses."""
    for filters in (
        ["--include=*-tiles/***", "--exclude=*"],
        ["--exclude=*.*.sqlite", "--include=*.sqlite", "--exclude=*"],
        ["--include=*.ready.json", "--exclude=*"],
    ):
        subprocess.run(
            ["rsync", "-rtz", "-e", " ".join(SSH)]
            + ["--rsync-path=cd /srv/salikums && runuser -u salikums -- rsync", *filters]
            + [f"{RUNTIME}/planning-vectors/"]
            + [f"{server}:/srv/salikums/.runtime/planning-vectors/"],
            check=True,
        )


def import_pvd_licences(server):
    """Run the importer here, writing to the server's database through an SSH tunnel."""
    settings = subprocess.run(
        [*SSH, server, "sed -n 's/^DATABASE_URL=//p' /etc/salikums/salikums.env"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    # The tunnel closes by itself once the importer is done with it.
    tunnel = ["-f", "-o", "ExitOnForwardFailure=yes", "-L", f"{TUNNEL_PORT}:127.0.0.1:5432"]
    subprocess.run([*SSH, *tunnel, server, "sleep 120"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(
        [sys.executable, "-m", "atlas.registers.import_licences", "pvd"],
        check=True,
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT / "backend"),
            "DATABASE_URL": settings.replace(":5432/", f":{TUNNEL_PORT}/"),
        },
    )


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
    # One failing publisher must not hold back the other source.
    for name, step in (("planning", refresh_planning), ("licences-pvd", import_pvd_licences)):
        try:
            step(server)
            print(f"{name}: sent", flush=True)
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


def install(server):
    uninstall()
    STATE.mkdir(parents=True, exist_ok=True)
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    # sys.executable keeps the project's own packages; /usr/sbin is for tools the importers may call.
    job = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, str(Path(__file__).resolve())]
        + ["run", server, "--if-due"],
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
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
