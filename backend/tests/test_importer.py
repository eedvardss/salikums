import sqlite3

import pytest

from atlas.companies.import_ur import import_snapshot


def test_incomplete_source_rejected_before_touching_database(tmp_path):
    p = tmp_path / "broken.db"
    sqlite3.connect(p).close()
    with pytest.raises(ValueError, match="Missing source tables"):
        import_snapshot(p)


def test_eis_winner_personal_codes_are_withheld_whatever_the_number_type_says(tmp_path):
    from atlas.companies.import_ur import write_procurement_contracts

    raw = tmp_path / "eis_e_iepirkumi_rezultati_2021.csv"
    header = "Pasutitaja_registracijas_numurs,Uzvaretaja_nosaukums,Uzvaretaja_registracijas_numurs,Uzvaretaja_registracijas_numura_veids,Uzvaretaja_valsts\n"
    raw.write_text(
        header
        + "90000012345,Inese,010190-12345,,\n"  # natural person, number type left blank
        + "90000012345,Birojs,LV01019012345,PVN maksātāja numurs,LVA\n"  # sole trader's VAT number
        + "90000012345,SIA A,40003900001,PVN maksātāja numurs,LVA\n",
        encoding="utf-8-sig",
    )

    class Copy:
        def __init__(self):
            self.rows = []

        def write_row(self, row):
            self.rows.append(row)

    copy = Copy()
    assert write_procurement_contracts(copy, raw, {"90000012345", "40003900001"}) == 4
    winners = [row[3].obj.get("Uzvaretaja_registracijas_numurs") for row in copy.rows]
    assert winners == [None, None, "40003900001", "40003900001"]


class FakeImportConnection:
    """Just enough psycopg for import_snapshot: COPY rows are kept per staging table."""

    def __init__(self, previous=None):
        self.tables, self.previous, self.snapshot = {}, previous, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def commit(self):
        pass

    def cursor(self):
        return self

    def copy(self, statement):
        rows = self.tables.setdefault(statement.split()[1], [])

        class Copy:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def write_row(self, row):
                rows.append(row)

        return Copy()

    def execute(self, statement, params=None):
        class Result:
            def __init__(self, rows):
                self.rows = rows

            def fetchone(self):
                return self.rows[0] if self.rows else None

            def fetchall(self):
                return self.rows

        if "to_regclass('public.snapshots')" in statement:
            return Result([("snapshots" if self.previous else None,)])
        if statement.startswith("SELECT counts FROM snapshots"):
            return Result([(self.previous,)])
        if "FROM source_records_staging GROUP BY" in statement:
            counted = {}
            for row in self.tables.get("source_records_staging", []):
                counted[row[1]] = counted.get(row[1], 0) + 1
            return Result(list(counted.items()))
        if statement.startswith("INSERT INTO snapshots_staging"):
            self.snapshot = params[2].obj
        return Result([])


def fixture_snapshot(tmp_path, officers=2):
    path = tmp_path / "SQLite" / "ur_data.db"
    path.parent.mkdir()
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE register (regcode TEXT, name TEXT)")
    db.execute("INSERT INTO register VALUES ('40000000001', 'SIA A')")
    db.execute(
        "CREATE TABLE financial_statements (id TEXT, legal_entity_registration_number TEXT, year NUMERIC)"
    )
    db.execute("INSERT INTO financial_statements VALUES ('1', '40000000001', 2025)")
    for table in ("income_statements", "balance_sheets", "cash_flow_statements"):
        db.execute(f"CREATE TABLE {table} (statement_id TEXT, value NUMERIC)")
    db.execute(
        "CREATE TABLE officers (id TEXT, at_legal_entity_registration_number TEXT, name TEXT, entity_type TEXT)"
    )
    db.executemany(
        "INSERT INTO officers VALUES (?,?,?,?)",
        [(str(i), "40000000001", f"Person {i}", "NATURAL_PERSON") for i in range(officers)],
    )
    db.commit()
    db.close()
    return path


def test_published_counts_are_taken_after_rights_requests_removed_rows(tmp_path, monkeypatch):
    import atlas.companies.discovery
    from atlas.companies import import_ur

    conn = FakeImportConnection()
    monkeypatch.setattr(import_ur.psycopg, "connect", lambda url: conn)
    monkeypatch.setattr(atlas.companies.discovery, "rebuild", lambda conn: None)

    def stage_identity(
        conn, src, table
    ):  # a suppression rule removes one officer from the staged copy
        conn.tables["source_records_staging"].pop()

    monkeypatch.setattr(import_ur, "stage_identity", stage_identity)
    import_ur.import_snapshot(fixture_snapshot(tmp_path))
    assert conn.snapshot["officers"] == 1 == len(conn.tables["source_records_staging"])


def test_an_essential_source_table_cannot_silently_become_empty(tmp_path):
    from atlas.companies.import_ur import verify_counts

    src = sqlite3.connect(fixture_snapshot(tmp_path))
    previous = {"companies": 1, "financial_reports": 1, "officers": 282749}
    counts = {"companies": 1, "financial_reports": 1, "officers": 0}
    with pytest.raises(ValueError, match="officers would be published empty"):
        verify_counts(FakeImportConnection(previous), src, counts, allow_large_drop=False)
    verify_counts(FakeImportConnection(previous), src, counts, allow_large_drop=True)
    verify_counts(
        FakeImportConnection(previous), src, {**counts, "officers": 5}, allow_large_drop=False
    )


def test_withdrawn_shareholder_data_is_never_imported():
    from atlas.companies import build_ur_snapshot, import_ur

    withdrawn = {"stockholders", "stockholders_joint_owners"}
    assert withdrawn.isdisjoint(build_ur_snapshot.REGISTER_TABLES)
    assert withdrawn.isdisjoint(import_ur.REGISTER_RECORD_TABLES)
