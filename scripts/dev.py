#!/usr/bin/env python3
"""Start only this checkout's services; logs and PID records stay in .runtime."""

import http.client
import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
RUNTIME.mkdir(exist_ok=True)


def ready(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status == 200
    except (OSError, http.client.HTTPException):  # not up yet: refused, reset, half-started
        return False


def launch(name, command, cwd, port, url):
    state_path = RUNTIME / f"{name}.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        try:
            os.kill(state["pid"], 0)
            if ready(url):
                print(f"{name} already ready: {url}")
                return
        except ProcessLookupError:
            pass
        except PermissionError:
            # Sandboxed callers may probe HTTP but cannot signal a server
            # started outside their sandbox, even with signal zero.
            if ready(url):
                print(f"{name} already ready: {url}")
                return
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(
                f"Port {port} is occupied. Stop that process or choose another port; no unrelated process was stopped."
            )
    environment = os.environ.copy()
    environment.setdefault("WATCHPACK_POLLING", "true")
    with (RUNTIME / f"{name}.log").open("ab") as log:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    state_path.write_text(json.dumps({"pid": process.pid, "cwd": str(cwd), "command": command}))
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if ready(url):
            print(f"{name} ready: {url}")
            return
        if process.poll() is not None:
            raise SystemExit(f"{name} exited. Read {RUNTIME / (name + '.log')}")
        time.sleep(0.5)
    raise SystemExit(f"{name} has not become ready. Read {RUNTIME / (name + '.log')}")


launch(
    "api",
    [
        str(ROOT / "backend/.venv/bin/uvicorn"),
        "atlas.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8100",
    ],
    ROOT / "backend",
    8100,
    "http://127.0.0.1:8100/api/v1/health",
)
launch(
    "web",
    ["npm", "run", "dev", "--", "--hostname", "127.0.0.1", "--port", "3000"],
    ROOT / "apps/web",
    3000,
    "http://127.0.0.1:3000",
)
print("Open http://127.0.0.1:3000 — logs are in .runtime/")
