import sqlite3

import pytest

from atlas.importer import import_snapshot


def test_incomplete_source_rejected_before_touching_database(tmp_path):
    p=tmp_path/'broken.db'
    sqlite3.connect(p).close()
    with pytest.raises(ValueError,match='Missing source tables'):
        import_snapshot(p)
