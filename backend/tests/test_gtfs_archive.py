import io
import zipfile

from atlas.maps.mobility.gtfs_archive import GtfsArchive

REQUIRED = {"routes.txt", "stops.txt"}


def zipped(*names):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name in names:
            archive.writestr(name, name)
    return output.getvalue()


def test_top_level_files_are_read_as_published():
    archive = GtfsArchive(zipped("routes.txt", "stops.txt"))
    assert archive.is_complete(REQUIRED)
    assert archive.open("routes.txt").read() == b"routes.txt"


def test_one_folder_around_every_file_is_ignored():
    # Rīgas satiksme, November 2026.
    archive = GtfsArchive(zipped("gtfs (4)/", "gtfs (4)/routes.txt", "gtfs (4)/stops.txt"))
    assert archive.is_complete(REQUIRED)
    assert archive.namelist() == ["routes.txt", "stops.txt"]
    assert archive.open("routes.txt").read() == b"gtfs (4)/routes.txt"


def test_files_spread_over_folders_stay_incomplete():
    assert not GtfsArchive(zipped("old/routes.txt", "new/stops.txt")).is_complete(REQUIRED)
    assert not GtfsArchive(zipped("routes.txt", "new/stops.txt")).is_complete(REQUIRED)
