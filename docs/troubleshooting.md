# Troubleshooting

- **PostgreSQL stops with "postmaster became multithreaded during startup".** This happens after some macOS updates when no locale is set. `start-db.sh` sets `LC_ALL=en_US.UTF-8` to prevent it.
- **The database lives in another folder.** Run `PG_DATA=/path/to/cluster ./scripts/start-db.sh`, or symlink `.runtime/postgres` to it. Without either, the script warns and creates a new, empty cluster.
- **A port is already in use.** `dev.sh` never stops other processes. Stop whatever runs on port 3000, 3001 or 8100 first.
- **The database runs in Docker.** After the import, run `python3 scripts/dev.py` instead of `dev.sh`.
- **A map layer says "nav importēti".** Run that source's importer (below). A layer stays hidden until its data is imported.
- **The forest importers fail to open the archive.** VMD publishes 7-Zip archives; install `bsdtar` (macOS has it; on Debian/Ubuntu `apt install libarchive-tools`).
- **PVD licences or TAPIS planning time out.** Both have refused connections from outside Latvia; run those importers from a Latvian IP address.
