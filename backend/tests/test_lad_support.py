"""LAD rural and fisheries support: legal persons only, exact linking, provenance, publication gates."""

import csv
import io
import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.funding import import_lad_support as importer
from atlas.funding import lad_support as lad

client = TestClient(app)
PERIOD = {"year": 2025, "start": "2024-10-16", "end": "2025-10-15"}
EU = {"key": "lad:eu_payments:2025", "layout": lad.LAYOUTS["eu_payments"]}
CRISIS = {"key": "lad:crisis_aid:2026", "layout": lad.LAYOUTS["crisis_aid"]}


def eu_row(
    name,
    municipality,
    measure="",
    eagf="",
    eafrd="",
    cofinance="",
    surname="",
    total=None,
    objective="SO1",
):
    """One 16-column line of the financial-year list; ``total`` holds EAGF, EAFRD, co-financing totals."""
    cells = [
        name,
        surname,
        "",
        municipality,
        measure,
        objective if measure else "",
        "",
        "",
        eagf,
        "",
        eafrd,
        "",
        cofinance,
        "",
        "",
        "",
    ]
    if total:
        cells[9], cells[11], cells[13] = total
        cells[14] = str(Decimal(total[1] or 0) + Decimal(total[2] or 0))
        cells[15] = str(Decimal(total[0] or 0) + Decimal(total[1] or 0))
    return cells


def csv_bytes(rows, encoding):
    out = io.StringIO()
    csv.writer(
        out, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\r\n"
    ).writerows(rows)
    # The real files carry a junk first line; the UTF-8 one has a second BOM that survives decoding.
    junk = "\ufeff" if encoding == "utf-16" else "\ufeff\ufeff"
    return (junk + "\r\n" + out.getvalue()).encode(encoding)


def eu_csv(*rows):
    return csv_bytes([[f"col{i}" for i in range(16)], *rows], "utf-16")


FARM = [
    eu_row('SIA  "Zaļā druva"', "Dobeles nov.", total=("500.00", "100.00", "20.00")),
    eu_row(
        'SIA  "Zaļā druva"',
        "Dobeles nov.",
        "I.1",
        eagf="500.00",
        eafrd="0.00",
        cofinance="0.00",
    ),
    eu_row(
        'SIA  "Zaļā druva"',
        "Dobeles nov.",
        "V.4",
        eagf="0.00",
        eafrd="100.00",
        cofinance="20.00",
    ),
    eu_row("Anna", "Dobeles nov.", surname="Testiņa", total=("90.00", "0.00", "0.00")),
    eu_row(
        "Anna",
        "Dobeles nov.",
        "I.1",
        surname="Testiņa",
        eagf="90.00",
        eafrd="0.00",
        cofinance="0.00",
    ),
    eu_row("03108230", "Dobeles nov.", total=("700.00", "0.00", "0.00")),
    eu_row(
        "03108230", "Dobeles nov.", "I.2", eagf="700.00", eafrd="0.00", cofinance="0.00"
    ),
    eu_row("Jānis Paraudziņš", "Dobeles nov.", total=("10.00", "0.00", "0.00")),
    eu_row(
        "Jānis Paraudziņš",
        "Dobeles nov.",
        "I.2",
        eagf="10.00",
        eafrd="0.00",
        cofinance="0.00",
    ),
    eu_row('IK  "Tīrumi"', "Tukuma nov.", total=("0.00", "40.00", "8.00")),
    eu_row(
        'IK  "Tīrumi"',
        "Tukuma nov.",
        "VI.4.",
        eagf="0.00",
        eafrd="40.00",
        cofinance="8.00",
    ),
    eu_row(
        'IK  "Tīrumi"',
        "Tukuma nov.",
        "I.4",
        eagf="0.00",
        eafrd="0.00",
        cofinance="0.00",
    ),
]


def parse(rows=FARM):
    return lad.parse_payments(lad.read_csv(eu_csv(*rows), "eu_payments"), EU, PERIOD)


def test_natural_persons_client_numbers_and_unprefixed_names_are_never_kept():
    records, counters = parse()
    names = {r["beneficiary_name"] for r in records}
    assert names == {'SIA "Zaļā druva"', 'IK "Tīrumi"'}
    assert (
        counters["natural_person"] == 1
        and counters["client_number"] == 1
        and counters["no_legal_form"] == 1
    )
    flat = json.dumps(records, default=str)
    assert "Testiņa" not in flat and "Paraudziņš" not in flat and "03108230" not in flat


def test_lines_split_into_funds_with_eu_and_national_shares_and_zero_lines_are_skipped():
    records, counters = parse()
    by_code = {(r["fund"], r["measure_code"]): r for r in records}
    assert by_code[("ELGF", "I.1")]["eu_amount"] == Decimal("500.00")
    assert by_code[("ELGF", "I.1")]["national_amount"] == 0
    elfla = by_code[("ELFLA", "V.4")]
    assert (elfla["eu_amount"], elfla["national_amount"]) == (
        Decimal("100.00"),
        Decimal("20.00"),
    )
    # "VI.4." in the file is the code "VI.4"; the measure name is LAD's own wording.
    assert (
        by_code[("ELFLA", "VI.4")]["measure_name"] == "Ieguldījumi materiālajos aktīvos"
    )
    assert len(records) == 3 and "totals_differ" not in counters
    assert all(r["year"] == 2025 and r["period_end"] == "2025-10-15" for r in records)


def test_lines_that_do_not_add_up_to_the_published_total_are_reported():
    bad = [FARM[0][:9] + ["999.00"] + FARM[0][10:], *FARM[1:3]]
    _, counters = parse(bad)
    assert counters["totals_differ"] == 1


def test_record_ids_are_stable_and_unique_across_identical_lines():
    first = parse()[0]
    again = parse()[0]
    assert [r["id"] for r in first] == [r["id"] for r in again]
    doubled = FARM[:3] + FARM[0:1] + FARM[1:3]
    ids = [r["id"] for r in parse(doubled)[0]]
    assert len(ids) == len(set(ids)) == 4
    assert all(i.startswith("lad:eu_payments:2025:") for i in ids)
    assert all(r["duplicate_name"] for r in parse(doubled)[0])


def test_crisis_list_uses_decimal_commas_and_pairs_national_subsidy_with_elgf():
    header = [
        "Saņēmēja vārds",
        "Saņēmēja uzvārds",
        "Administratīvā teritorija",
        "Pasākums",
        "Mērķis",
        "No",
        "Līdz",
        "ELGF",
        "Valsts",
        "Kopā",
    ]
    rows = [
        header,
        ['SIA "Paraugogas"', "", " Ludzas nov.", "", "", "", "", "", "", "8497"],
        ['SIA "Paraugogas"', "", " Ludzas nov.", "IV.5", "", "27.04.2026", "01.10.2026", "4287,14", "4209,86", ""],
    ]  # fmt: skip
    body = csv_bytes(rows, "utf-8")
    parsed, _ = lad.parse_payments(
        lad.read_csv(body, "crisis_aid"), CRISIS, {**PERIOD, "year": 2026}
    )
    (record,) = parsed
    assert record["fund"] == "ELGF" and record["eu_amount"] == Decimal("4287.14")
    assert (
        record["national_amount"] == Decimal("4209.86")
        and record["project_start"] == "2026-04-27"
    )
    assert record["municipality"] == "Ludzas nov."


def test_unexpected_list_layout_fails_closed():
    with pytest.raises(ValueError):
        lad.read_csv("a;b\n1;2\n".encode("utf-16"), "eu_payments")


def company(
    number,
    name,
    type_="SIA",
    address="Dobeles nov., Dobele, Skolas iela 1",
    status="active",
    **extra,
):
    quoted = name.split('"')[1] if '"' in name else ""
    return {"registration_number": number, "name": name, "status": status, "address": address,
            "name_in_quotes": quoted, "type": type_, "type_text": extra.get("type_text", ""), "index": extra.get("index")}  # fmt: skip


REGISTER = [
    company(
        "40000000001",
        'Sabiedrība ar ierobežotu atbildību "Zaļā druva"',
        type_text="Sabiedrība ar ierobežotu atbildību",
    ),
    company(
        "40000000002", 'SIA "Dubultais"', address="Tukuma nov., Tukums, Dārza iela 2"
    ),
    company(
        "40000000003", 'SIA "Dubultais"', address="Tukuma nov., Tukums, Mežu iela 3"
    ),
    company(
        "40000000004",
        'SIA "Vecais"',
        address="Tukuma nov., Tukums, Dārza iela 2",
        status="inactive",
    ),
    company("40000000005", 'SIA "Vecais"', address="Tukuma nov., Tukums, Dārza iela 9"),
    company(
        "40000000006",
        'Zemnieku saimniecība "IEVAS"',
        type_="ZEM",
        type_text="Zemnieku saimniecība",
    ),
    company("40000000007", 'SIA "IEVAS"'),
    company(
        "40000000008",
        'IK "Tīrumi"',
        type_="IK",
        address="Tukuma nov., Jaunsāti",
        type_text="Individuālais komersants",
    ),
]


def link_one(form, name, municipality="Dobeles nov.", **extra):
    record = {
        "source_key": "k",
        "id": "k:1",
        "form": form,
        "beneficiary_name": name,
        "municipality": municipality,
        **extra,
    }
    outcome = lad.link([record], REGISTER)
    return record, outcome


def test_exact_name_and_municipality_link_with_the_method_recorded():
    record, _ = link_one("SIA", 'SIA  "Zaļā druva"'.replace("  ", " "))
    assert (
        record["company_number"] == "40000000001"
        and record["match_method"] == "name_municipality"
    )
    assert record["legal_form"] == "SIA" and record["sole_trader"] is False
    assert (
        link_one("ZS", 'ZS Zemnieku saimniecība "IEVAS"')[0]["company_number"]
        == "40000000006"
    )


def test_unlinked_reasons_are_stored_not_guessed():
    assert (
        link_one("SIA", 'SIA "Zaļā druva"', "Rīga")[0]["match_note"] == "place_differs"
    )
    assert link_one("SIA", 'SIA "Nezināmais"')[0]["match_note"] == "no_name_match"
    # Two companies of one name in one municipality, both active: never picked.
    assert (
        link_one("SIA", 'SIA "Dubultais"', "Tukuma nov.")[0]["match_note"]
        == "ambiguous"
    )
    # An inactive namesake is ignored when exactly one active company fits.
    assert (
        link_one("SIA", 'SIA "Vecais"', "Tukuma nov.")[0]["company_number"]
        == "40000000005"
    )
    record, outcome = link_one("SIA", 'SIA "Zaļā druva"', duplicate_name=True)
    assert record["company_number"] is None and record["match_note"] == "duplicate_name"
    assert outcome == {"duplicate_name": 1}


def test_legal_form_prefix_must_fit_the_register_type_and_sole_traders_are_flagged():
    # "ZS Ievas" never links to the SIA of the same name, nor "SIA Ievas" to the farm.
    assert link_one("SIA", 'SIA "IEVAS"')[0]["company_number"] == "40000000007"
    assert link_one("ZS", 'ZS "IEVAS"')[0]["company_number"] == "40000000006"
    record, _ = link_one("IK", 'IK "Tīrumi"', "Tukuma nov.")
    assert record["company_number"] == "40000000008" and record["sole_trader"] is True


def test_postal_code_replaces_municipality_for_project_lists():
    register = [
        company(
            "40000000009", 'SIA "Zivis"', address="Tukuma nov., Engure", index=3113.0
        )
    ]
    index = lad.Companies(register)
    assert index.match("SIA", 'SIA "Zivis"', postal="LV-3113")[:3] == (
        "40000000009",
        "SIA",
        "name_postal_code",
    )
    assert index.match("SIA", 'SIA "Zivis"', postal="LV-3114")[3] == "place_differs"
    assert lad.postal_code("3113.0") == "LV-3113" and lad.postal_code(None) is None


def ejzf_line(name, number, postal="LV-3113"):
    return [name, "neattiecas", number, "F022.10 - Akvakultūra", "Kopsavilkums", "08.04.2015", "15.11.2022",
            "100,00", "100,00", "75,00", postal, "2. prioritāte", "", ""]  # fmt: skip


def test_fisheries_projects_keep_legal_persons_only_without_vessel_register_numbers():
    rows = [
        ejzf_line('SIA "Zivis"', "14-00-1"),
        ejzf_line("Uldis Lūsis", "14-00-2"),
        ejzf_line("IK  Kaspars Testlauris", "14-00-3"),
    ]
    projects, counters = lad.parse_projects(
        [lad.ejzf_project(r) for r in rows], "lad:ejzf"
    )
    assert [p["id"] for p in projects] == ["lad:ejzf:14-00-1", "lad:ejzf:14-00-3"]
    assert counters == {"no_legal_form": 1}
    assert projects[0]["public_funding"] == Decimal("100.00") and projects[0][
        "eu_funding"
    ] == Decimal("75.00")
    assert (
        projects[0]["fund"] == "EJZF" and projects[0]["measure_name"] == "Akvakultūra"
    )
    assert "neattiecas" not in json.dumps(projects, default=str)
    with pytest.raises(ValueError):
        lad.parse_projects([lad.ejzf_project(rows[0])] * 2, "lad:ejzf")


def ejzaf_line(name, number, location="Engures pag., Tukuma nov."):
    return [number, name, "neattiecas", "U10204 - Atbalsts", "Furgons", "Mērķis", "2022-11-25 00:00:00",
            "2024-04-03 00:00:00", "28254", "EJZAF", "1.1.1.", "0.7", "0052430", location, "2."]  # fmt: skip


def test_ejzaf_projects_use_the_municipality_from_the_published_location():
    project = lad.ejzaf_project(ejzaf_line('SIA "Zivis"', "22-1"))
    assert project["municipality"] == "Tukuma nov." and project["eu_rate"] == Decimal(
        "0.7"
    )
    assert project["project_start"] == "2022-11-25" and project[
        "public_funding"
    ] == Decimal(28254)
    assert (
        lad.ejzaf_project(ejzaf_line('SIA "Zivis"', "22-1", "Jūrmala"))["municipality"]
        == "Jūrmala"
    )


PORTAL = """<a href="https://www.lad.gov.lv/lv/media/18325/download?attachment">
 Eksportēt pilnu sarakstu par 2024-2025 finanšu gadu / Export (csv) 🠋 </a>
<a href="https://www.lad.gov.lv/lv/media/18955/download?attachment">  Eksportēt pilnu sarakstu par 2026.gadā izmaksāto atbalstu nelabvēlīgu (csv) 🠋 </a>"""
FISHERIES = """<a href="/lv/media/19069/download?attachment">EJZAF apstiprinātie projekti (lēmums pieņemts līdz 30.06.2026.) xlsx</a>
<a href="/lv/media/17798/download?attachment">EJZF apstiprinātie projekti xlsx</a>
<a href="/lv/media/17804/download?attachment">EJZF apstiprinātie projekti csv</a>"""


def test_export_links_and_periods_are_resolved_from_the_official_pages():
    found = importer.resolve(PORTAL, FISHERIES)
    assert found["eu_payments"]["url"].endswith("/media/18325/download?attachment")
    assert (
        found["eu_payments"]["year"],
        str(found["eu_payments"]["start"]),
        str(found["eu_payments"]["end"]),
    ) == (2025, "2024-10-16", "2025-10-15")
    assert found["crisis_aid"]["year"] == 2026 and found["crisis_aid"]["end"] is None
    assert (
        found["ejzaf"]["url"]
        == "https://www.lad.gov.lv/lv/media/19069/download?attachment"
    )
    assert found["ejzf"]["url"].endswith("/media/17804/download?attachment")
    with pytest.raises(ValueError, match="not found"):
        importer.resolve(PORTAL, "")
    with pytest.raises(ValueError, match="financial year"):
        importer.resolve(PORTAL.replace("2024-2025", "2020-2025"), FISHERIES)


def test_download_hosts_are_allow_listed_and_other_licences_stop_the_import():
    for url in (
        "http://www.lad.gov.lv/x",
        "https://evil.example/x",
        "https://user@www.lad.gov.lv/x",
        "https://www.lad.gov.lv:8443/x",
    ):
        with pytest.raises(ValueError):
            importer.fetch(url)
    ok = json.dumps({"result": {"name": importer.PACKAGE, "license_id": "CC0-1.0"}})
    assert importer.licence(ok) == "CC0-1.0"
    with pytest.raises(ValueError, match="CC0"):
        importer.licence(
            json.dumps({"result": {"name": importer.PACKAGE, "license_id": "cc-by"}})
        )


def workbook(rows):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.append(['"Programmas" darbību saraksts'])
    sheet.append([])
    sheet.append(
        ["Darbības numurs (unikālais darbības kods) ", *[f"c{i}" for i in range(14)]]
    )
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_collect_keeps_provenance_archives_raw_files_and_drops_unmatched_sole_traders(
    tmp_path,
):
    farm = FARM + [eu_row('IK  "Nezināmais"', "Tukuma nov.", total=("30.00", "0", "0")),
                   eu_row('IK  "Nezināmais"', "Tukuma nov.", "I.1", eagf="30.00", eafrd="0", cofinance="0")]  # fmt: skip
    crisis = csv_bytes([[f"c{i}" for i in range(10)]], "utf-8")
    files = {
        "https://www.lad.gov.lv/lv/media/18325/download?attachment": eu_csv(*farm),
        "https://www.lad.gov.lv/lv/media/18955/download?attachment": crisis,
        "https://www.lad.gov.lv/lv/media/17804/download?attachment": ("head\n" + ";".join(ejzf_line('SIA "Zaļā druva"', "14-1", "LV-2000")) + "\n").encode("utf-8-sig"),
        "https://www.lad.gov.lv/lv/media/19069/download?attachment": workbook([ejzaf_line('SIA "Zaļā druva"', "22-1", "Dobele, Dobeles nov.")]),
    }  # fmt: skip
    modified = datetime(2026, 5, 29, tzinfo=UTC)

    def fetcher(url):
        if url == importer.CATALOGUE:
            return json.dumps(
                {"result": {"name": importer.PACKAGE, "license_id": "CC0-1.0"}}
            ).encode(), None
        if url == importer.PORTAL:
            return PORTAL.encode(), None
        if url == importer.FISHERIES:
            return FISHERIES.encode(), None
        return files[url], modified

    snapshot = importer.collect(tmp_path, REGISTER, fetcher)
    assert sorted(s["source_key"] for s in snapshot["sources"]) == [
        "lad:crisis_aid:2026", "lad:ejzaf", "lad:ejzf", "lad:eu_payments:2025",
    ]  # fmt: skip
    sources = {s["kind"]: s for s in snapshot["sources"]}
    assert (
        sources["eu_payments"]["licence_id"] == "CC0-1.0"
        and sources["eu_payments"]["row_count"] == 3
    )
    assert (
        sources["eu_payments"]["period_end"] == "2025-10-15"
        and sources["crisis_aid"]["partial"] is True
    )
    assert (
        len(sources["eu_payments"]["sha256"]) == 64
        and len(list(tmp_path.iterdir())) == 4
    )
    # The unmatched sole trader is dropped, the matched one kept; nobody else is a natural person.
    assert snapshot["dropped_unmatched_sole_traders"] == {"payments": 1, "projects": 0}
    assert {r["beneficiary_name"] for r in snapshot["payments"]} == {
        'SIA "Zaļā druva"',
        'IK "Tīrumi"',
    }
    assert snapshot["outcomes"]["payments"]["name_municipality"] == 3
    assert {p["fund"] for p in snapshot["projects"]} == {"EJZF", "EJZAF"}
    assert all(
        p["company_number"] == "40000000001"
        for p in snapshot["projects"]
        if p["fund"] == "EJZAF"
    )
    assert importer.summary(snapshot)["linked_payment_lines"] == 3


class Recorder:
    """Connection that records SQL and reports the tables as present with no rows."""

    def __init__(self):
        self.statements = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement, params=None):
        self.statements.append(str(statement))

        class Result:
            def scalar(self):
                return True

            def scalar_one(self):
                return 0

            def one(self):
                return (0, None)

            def mappings(self):
                return []

        return Result()


def use(monkeypatch, conn):
    monkeypatch.setattr(
        lad, "engine", lambda: type("E", (), {"connect": lambda self: conn})()
    )


def test_company_only_mode_withholds_sole_traders_but_local_mode_does_not(monkeypatch):
    conn = Recorder()
    use(monkeypatch, conn)
    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
    lad.company_support("40000000001")
    assert not any("NOT sole_trader" in s for s in conn.statements)
    conn.statements.clear()
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.setenv("ATLAS_PUBLIC_LAUNCH_APPROVED", "true")
    result = lad.company_support("40000000001")
    data_queries = [s for s in conn.statements if "company_number=:reg" in s]
    assert data_queries and all("NOT sole_trader" in s for s in data_queries)
    assert lad.support_count(conn, "40000000001") == 0
    assert result["available"] and result["total"] == 0 and result["notes"]


def test_endpoint_is_empty_without_tables_validates_the_number_and_respects_the_gate(
    monkeypatch,
):
    class Missing(Recorder):
        def execute(self, statement, params=None):
            assert "to_regclass" in str(statement)
            return type("R", (), {"scalar": lambda self: False})()

    use(monkeypatch, Missing())
    body = client.get("/api/v1/companies/40000000001/rural-support").json()
    assert body["available"] is False and body["total"] == 0 and body["items"] == []
    assert lad.support_count(Missing(), "40000000001") is None
    assert client.get("/api/v1/companies/4000000001/rural-support").status_code == 422
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    assert client.get("/api/v1/companies/40000000001/rural-support").status_code == 503
