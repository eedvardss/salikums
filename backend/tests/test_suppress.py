"""Rights-request suppression list: matching, import-time application and persistence."""

import os

import pytest

from atlas.persons import suppress
from atlas.persons.identity import Evidence

FLAGS = ("ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES",)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for flag in FLAGS:
        monkeypatch.delenv(flag, raising=False)


def evidence(company, source_id, name, code=None, table="officers", forename="", surname=""):
    return Evidence(f"{table}:{company}:{source_id}", company, table, str(source_id), name, forename, surname,
                    code, None, None, None)  # fmt: skip


def test_rule_keys_keep_accents_and_cover_both_name_orders():
    assert suppress.rule_keys("Anna Paraudziņa") == ["anna paraudziņa", "paraudziņa anna"]
    assert "testiņa anna marija" in suppress.rule_keys("Anna Marija Testiņa")
    assert suppress.rule_keys("  Anna   PARAUDZIŅA ") == suppress.rule_keys("Anna Paraudziņa")


def rule(name, code=None, company=None):
    return suppress.Rule(1, suppress.rule_keys(name), code, company)


def test_a_rule_matches_name_in_either_order_within_its_context():
    anna = evidence("40000000001", 1, "Testiņa Anna", "010190-*****")
    assert suppress.matches(rule("Anna Testiņa"), anna)
    assert suppress.matches(rule("Anna Testiņa", code="010190-*****"), anna)
    assert not suppress.matches(rule("Anna Testiņa", code="020202-*****"), anna)
    assert not suppress.matches(rule("Anna Testiņa", company="40000000002"), anna)
    assert suppress.matches(rule("Anna Testiņa", company="40000000001"), anna)
    assert not suppress.matches(rule("Anna Testlina"), anna)
    # A structured name matches through its parts, even when the full name is stored differently.
    structured = evidence("40000000001", 2, "A. Testiņa", forename="Anna", surname="Testiņa")
    assert suppress.matches(rule("Anna Testiņa"), structured)
    # Accents are significant: a different spelling is another person.
    assert not suppress.matches(
        rule("Anna Paraudzina"), evidence("40000000001", 3, "Anna Paraudziņa")
    )


class StagedConnection:
    """Records what drop_staged deletes; serves the staged joint-owner rows."""

    def __init__(self, joint_rows=()):
        self.joint_rows, self.deleted_references, self.deleted_joint = list(joint_rows), [], []

    def execute(self, statement, params=()):
        class Result(list):
            def fetchall(self):
                return list(self)

        if "members_joint_owners" in str(params) and statement.lstrip().startswith("SELECT"):
            return Result(self.joint_rows)
        if "unnest" in statement:
            self.deleted_joint += list(zip(*params, strict=True))
        elif (
            statement.startswith("DELETE")
            and "reference = ANY" in statement
            and "USING" not in statement
        ):
            self.deleted_references += params[0]
        return Result()


def test_reimport_removes_every_occurrence_a_live_rule_removed(monkeypatch):
    """apply_live matches on the group's keys; the import pass must too, or people come back."""
    code = "010190-*****"
    structured = evidence(
        "40000000001",
        1,
        "Anna Marija Testiņa Paraudziņa",
        code,
        forename="Anna Marija",
        surname="Testiņa Paraudziņa",
    )
    surname_first = evidence(
        "40000000002", 2, "Testiņa Paraudziņa Anna Marija", code
    )  # UR officer spelling
    records = [structured, surname_first]
    monkeypatch.setattr(
        suppress, "load_rules", lambda conn: [rule("Anna Marija Testiņa Paraudziņa", code=code)]
    )
    conn = StagedConnection()
    assert suppress.drop_staged(conn, records, "t_staged", "t_source") == {
        structured.reference,
        surname_first.reference,
    }
    assert set(conn.deleted_references) == {structured.reference, surname_first.reference}


def test_joint_owner_rows_follow_the_removed_person():
    removed = [("40000000001", {"sarmīte testaule", "testaule sarmīte"})]
    rows = [
        ("40000000001", "members_joint_owners", "512", "Testaule Sarmīte", "NATURAL_PERSON"),
        ("40000000001", "members_joint_owners", "513", "Juris Kalns", "NATURAL_PERSON"),
        (
            "40000000002",
            "members_joint_owners",
            "514",
            "Testaule Sarmīte",
            "NATURAL_PERSON",
        ),  # other company
        ("40000000003", "stockholders_joint_owners", "515", "Juris Kalns", "NATURAL_PERSON"),
        ("40000000004", "members_joint_owners", "516", "SIA Testaule Sarmīte", "LEGAL_ENTITY"),
    ]
    named = suppress.Rule(2, suppress.rule_keys("Juris Kalns"), company_number="40000000003")
    assert suppress.joint_owner_victims(rows, removed, [named], {"40000000004"}) == [
        ("40000000001", "members_joint_owners", "512"),
        ("40000000003", "stockholders_joint_owners", "515"),
    ]


def test_import_pass_removes_joint_owner_rows_of_a_suppressed_person(monkeypatch):
    anna = evidence("40000000001", 1, "Testaule Sarmīte", "010190-*****")
    monkeypatch.setattr(
        suppress, "load_rules", lambda conn: [rule("Sarmīte Testaule", code="010190-*****")]
    )
    conn = StagedConnection(
        [("40000000001", "members_joint_owners", "512", "Testaule Sarmīte", "NATURAL_PERSON")]
    )
    assert suppress.drop_staged(conn, [anna], "t_staged", "t_source") == {anna.reference}
    assert conn.deleted_joint == [("40000000001", "members_joint_owners", "512")]


def test_cli_waits_for_a_running_import_before_changing_published_data(monkeypatch):
    statements = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, statement, params=()):
            statements.append((statement, params))

    def add_rule(conn, request, reference=None):
        statements.append(("add_rule", request.name))
        return 1, {"source_records": 1}, []

    monkeypatch.setattr(suppress.psycopg, "connect", lambda url: Connection())
    monkeypatch.setattr(suppress, "add_rule", add_rule)
    suppress.main(
        ["add", "--name", "Anna Testiņa", "--code", "010190-*****", "--request-ref", "2026-001"]
    )
    assert statements[0] == ("SELECT pg_advisory_xact_lock(%s)", (suppress.IMPORT_LOCK,))
    assert statements[1] == ("add_rule", "Anna Testiņa")
    assert suppress.IMPORT_LOCK == 621913  # the importer's lock


@pytest.mark.parametrize(
    "arguments,message",
    [
        ({"name": "Testiņa", "masked_code": "010190-*****"}, "full name"),
        ({"name": "Anna Testiņa", "masked_code": "010190"}, "masked code"),
        ({"name": "Anna Testiņa", "company_number": "123"}, "11 digits"),
        ({"name": "Anna Testiņa"}, "all-namesakes"),
        (
            {"name": "Anna Testiņa", "masked_code": "010190-*****", "request_ref": " "},
            "request reference",
        ),
    ],
)
def test_rules_are_validated_before_the_database_is_touched(arguments, message):
    arguments = {"request_ref": "2026-001", **arguments}
    with pytest.raises(ValueError, match=message):
        suppress.add_rule(None, suppress.SuppressionRequest(**arguments))


integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL"
)


@pytest.fixture
def conn():
    """A transaction that is always rolled back; the real data is never changed."""
    import psycopg

    from atlas.core.db import psycopg_url

    connection = psycopg.connect(psycopg_url())
    try:
        suppress.ensure_table(connection)
        connection.execute(
            "DELETE FROM atlas_private.person_suppressions"
        )  # visible inside this transaction only
        yield connection
    finally:
        connection.rollback()
        connection.close()


def tables(conn):
    conn.execute("""CREATE TEMP TABLE t_records (company_number text, table_name text, source_id text, data jsonb)
        ON COMMIT DROP""")
    conn.execute("""CREATE TEMP TABLE t_evidence (reference text, company_number text, table_name text,
        source_id text, source_name text, masked_code text, name_keys text[]) ON COMMIT DROP""")
    for company, source_id, name, code, table in (
        ("40000000001", "1", "Anna Testiņa", "010190-*****", "officers"),
        ("40000000002", "7", "Anna Testiņa", "010190-*****", "members"),
        ("40000000003", "9", "Anna Testiņa", "020202-*****", "officers"),
        ("40000000001", "2", "Juris Kalns", "030303-*****", "officers"),
    ):
        conn.execute(
            "INSERT INTO t_records VALUES (%s,%s,%s,%s)", (company, table, source_id, "{}")
        )
        conn.execute(
            "INSERT INTO t_evidence VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                f"{table}:{company}:{source_id}",
                company,
                table,
                source_id,
                name,
                code,
                suppress.rule_keys(name),
            ),
        )


@integration
def test_adding_a_rule_removes_every_role_of_that_person_only(conn):
    tables(conn)
    suppress.ensure_table(conn)
    conn.execute(
        """INSERT INTO atlas_private.person_suppressions (label,name_keys,masked_code,request_ref)
        VALUES ('Anna Testiņa',%s,'010190-*****','t')""",
        (suppress.rule_keys("Anna Testiņa"),),
    )
    counts, companies = suppress.apply_live(conn, "t_evidence", "t_records")
    assert (counts["source_records"], counts["person_evidence"]) == (2, 2)
    assert companies == ["40000000001", "40000000002"]
    left = conn.execute(
        "SELECT source_name,masked_code FROM t_evidence ORDER BY reference"
    ).fetchall()
    assert left == [("Juris Kalns", "030303-*****"), ("Anna Testiņa", "020202-*****")]
    assert conn.execute("SELECT count(*) FROM t_records").fetchone()[0] == 2


@integration
def test_company_context_rule_leaves_the_same_name_elsewhere(conn):
    tables(conn)
    conn.execute(
        """INSERT INTO atlas_private.person_suppressions (label,name_keys,company_number,request_ref)
        VALUES ('Anna Testiņa',%s,'40000000003','t')""",
        (suppress.rule_keys("Anna Testiņa"),),
    )
    counts, companies = suppress.apply_live(conn, "t_evidence", "t_records")
    assert counts["person_evidence"] == 1 and companies == ["40000000003"]
    assert (
        conn.execute(
            "SELECT count(*) FROM t_evidence WHERE source_name=%s", ("Anna Testiņa",)
        ).fetchone()[0]
        == 2
    )


@integration
def test_import_drops_suppressed_people_before_publication_and_keeps_doing_so(conn):
    conn.execute(
        "CREATE TEMP TABLE t_source (company_number text, table_name text, source_id text, data jsonb) ON COMMIT DROP"
    )
    conn.execute(
        "CREATE TEMP TABLE t_staged (reference text, company_number text, table_name text, source_id text) ON COMMIT DROP"
    )
    records = [
        evidence("40000000001", 1, "Anna Testiņa", "010190-*****"),
        evidence("40000000001", 2, "Juris Kalns"),
    ]
    for record in records:
        conn.execute(
            "INSERT INTO t_source VALUES (%s,%s,%s,%s)",
            (record.company_number, record.table_name, record.source_id, "{}"),
        )
        conn.execute(
            "INSERT INTO t_staged VALUES (%s,%s,%s,%s)",
            (record.reference, record.company_number, record.table_name, record.source_id),
        )
    suppress.ensure_table(conn)
    assert suppress.drop_staged(conn, records, "t_staged", "t_source") == set()
    conn.execute(
        """INSERT INTO atlas_private.person_suppressions (label,name_keys,masked_code,request_ref)
        VALUES ('Anna Testiņa',%s,'010190-*****','t')""",
        (suppress.rule_keys("Anna Testiņa"),),
    )
    # The same snapshot imported again gives the same answer: the rule outlives the data it removed.
    for _ in range(2):
        dropped = suppress.drop_staged(conn, records, "t_staged", "t_source")
        assert dropped == {"officers:40000000001:1"}
    assert conn.execute("SELECT source_id FROM t_source").fetchall() == [("2",)]
    assert conn.execute("SELECT source_id FROM t_staged").fetchall() == [("2",)]


@integration
def test_special_category_roles_follow_the_switch(conn, monkeypatch):
    conn.execute(
        "CREATE TEMP TABLE t_source (company_number text, table_name text, source_id text, data jsonb) ON COMMIT DROP"
    )
    conn.execute(
        "CREATE TEMP TABLE t_staged (reference text, company_number text, table_name text, source_id text) ON COMMIT DROP"
    )
    party, firm = "40000000001", "40000000002"
    conn.execute("INSERT INTO t_source VALUES (%s,'political_parties','p','{}')", (party,))
    records = [evidence(party, 1, "Anna Testiņa"), evidence(firm, 2, "Juris Kalns")]
    for record in records:
        conn.execute(
            "INSERT INTO t_source VALUES (%s,%s,%s,%s)",
            (record.company_number, record.table_name, record.source_id, "{}"),
        )
        conn.execute(
            "INSERT INTO t_staged VALUES (%s,%s,%s,%s)",
            (record.reference, record.company_number, record.table_name, record.source_id),
        )
    assert (
        suppress.drop_staged(conn, records, "t_staged", "t_source") == set()
    )  # default: shown as before
    monkeypatch.setenv("ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES", "true")
    assert suppress.drop_staged(conn, records, "t_staged", "t_source") == {f"officers:{party}:1"}
    assert (
        conn.execute("SELECT count(*) FROM t_source WHERE table_name='officers'").fetchone()[0] == 1
    )


@integration
def test_professional_profiles_are_removed_only_when_the_rule_says_so(conn):
    from atlas.persons.professional_importer import ensure_schema

    schema = "suppress_test"
    conn.execute(f"CREATE SCHEMA {schema}")
    ensure_schema(conn, schema)
    keys = suppress.rule_keys("Anna Testiņa")
    conn.execute(
        f"""INSERT INTO {schema}.professional_profiles (reference,kind,source_id,given_name,surname,name,
        name_keys,search_key,source_url,acquired_at) VALUES ('bis:specialist:1','s','1','Anna','Testiņa','Anna Testiņa',
        %s,'anna testiņa','u',now())""",
        (keys,),
    )
    conn.execute(
        f"""INSERT INTO {schema}.professional_credentials (id,profile_reference,source_url,acquired_at)
        VALUES ('c','bis:specialist:1','u',now())"""
    )
    conn.execute(
        """INSERT INTO atlas_private.person_suppressions (label,name_keys,masked_code,request_ref,professionals)
        VALUES ('Anna Testiņa',%s,'010190-*****','t',false)""",
        (keys,),
    )
    assert suppress.apply_professionals(conn, schema) == 0
    conn.execute("UPDATE atlas_private.person_suppressions SET professionals=true")
    assert suppress.apply_professionals(conn, schema) == 1
    assert (
        conn.execute(f"SELECT count(*) FROM {schema}.professional_credentials").fetchone()[0] == 0
    )
