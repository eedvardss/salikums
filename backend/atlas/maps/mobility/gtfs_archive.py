"""Open a published GTFS ZIP whose files sit at the top level or inside one folder.

GTFS asks for top-level files, but Rīgas satiksme published its November 2026 timetable
with everything inside a single folder. That is still unambiguous; any other nesting is not.
"""

import io
import zipfile


class GtfsArchive:
    """A GTFS ZIP read by plain file name (``routes.txt``), wherever its one folder is."""

    def __init__(self, raw):
        self._zip = zipfile.ZipFile(io.BytesIO(raw))
        names = [name for name in self._zip.namelist() if not name.endswith("/")]
        self._folder = _single_folder(names)
        self._names = [name.removeprefix(self._folder) for name in names]

    @property
    def expanded_bytes(self):
        return sum(entry.file_size for entry in self._zip.infolist())

    def namelist(self):
        return list(self._names)

    def open(self, name):
        return self._zip.open(self._folder + name)

    def is_complete(self, required):
        """Every required file is there and no name appears twice."""
        return len(self._names) == len(set(self._names)) and set(required) <= set(self._names)


def _single_folder(names):
    """The folder holding every file (``"gtfs/"``), or ``""`` when there is no such folder."""
    folders = {name.rpartition("/")[0] for name in names}
    folder = folders.pop() if len(folders) == 1 else ""
    return f"{folder}/" if folder else ""
