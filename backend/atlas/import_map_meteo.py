"""Refresh the LVĢMC meteo layer by hand (CC0 hourly station observations).

python -m atlas.import_map_meteo
The API also starts this in the background when a request finds the snapshot
older than ATLAS_METEO_REFRESH_MINUTES; there is no scheduler.
"""

import json

from .map_meteo import refresh


def main():
    print(json.dumps(refresh(), ensure_ascii=False))


if __name__ == "__main__":
    main()
