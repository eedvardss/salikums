"""LAD rural and fisheries support per legal-person beneficiary (CC0-1.0, publisher: Lauku atbalsta dienests).

Sources, all linked from the CC0 data.gov.lv dataset ``lauku-atbalsta-dienesta-maksajumu-sanemeji``:

* the full ELGF/ELFLA beneficiary list of the latest financial year (CSV, UTF-16);
* the national and ELGF crisis support paid in the current calendar year (CSV);
* the EJZF (2014-2020) and EJZAF (2021-2027) lists of approved fisheries projects.

LAD publishes no registration numbers, so a beneficiary is linked to a company only by its
exact name plus its municipality (project lists: postal code) when exactly one company fits.
The match method is stored; unmatched legal persons stay stored but are never shown.

Natural persons are never stored: rows with a surname, bare LAD client numbers and names
without a legal-form prefix are dropped while parsing. Sole traders (IK) are legal persons for
LAD but carry a person's name more often than other forms, so they are flagged and withheld in
company-only mode. These are payments or approved projects of one support scheme and are never
added to EU-fund projects (CFLA) or procurement.
"""

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import clean
from ..core.publication import person_publication_enabled, require_publication

# Prefix LAD puts before every legal-person name -> register types it may belong to (None: any).
FORMS = {
    "SIA": {"SIA"},
    "AS": {"AS"},
    "ZS": {"ZEM"},
    "IK": {"IK"},
    "BDR": {"BDR"},
    "KS": {"KB", "KS"},
    "NOD": {"NOD"},
    "ZVJ": {"ZVJ"},
    "PS": {"PS"},
    "REL": None,
    "PSV": None,
    "PPI": None,
    "TPI": None,
    "APP": None,
    "IU": None,
}
SOLE_TRADER = "IK"
MEASURES = {
    "I.1": "Ilgtspēju sekmējošais ienākumu pamatatbalsts",
    "I.2": "Ilgtspēju sekmējošais pārdalošais ienākumu papildatbalsts",
    "I.3": "Ienākumu papildatbalsts gados jauniem lauksaimniekiem",
    "I.4": "Klimatiskās un vidiskās shēmas",
    "I.5": "Mazajiem lauksaimniekiem paredzēti maksājumi",
    "I.6": "Saistītais ienākumu atbalsts",
    "II.2": "Vienotā platībmaksājuma shēma",
    "II.4": "Maksājums par klimatam un videi labvēlīgām lauksaimniecības praksēm",
    "II.7": "Brīvprātīgs saistītais atbalsts",
    "II.9": "Mazo lauksaimnieku atbalsta shēma",
    "III.1": "Augļu un dārzeņu nozarē",
    "III.2": "Biškopības produktu nozarē",
    "III.6": "Citās lauksaimniecības nozarēs",
    "IV.3": "ES skolu apgādes programma (augļi, dārzeņi, piens)",
    "IV.5": "Atbalsts augļu un dārzeņu nozarē",
    "IX.1": "Informācijas un veicināšanas pasākumi",
    "V.1": "Vides, klimata un citas pārvaldības saistības",
    "V.4": "Investīcijas, to vidū investīcijas apūdeņošanā",
    "V.5": "Gados jaunu lauksaimnieku, jaunpienācēju un lauku jaunuzņēmumu darījumdarbības uzsākšana",
    "V.6": "Riska pārvaldības instrumenti",
    "V.7": "Sadarbība",
    "V.8": "Zināšanu apmaiņa un informācijas izplatīšana",
    "VI.1": "Zināšanu pārneses un informācijas pasākumi",
    "VI.14": "Ražotāju grupu un organizāciju izveide",
    "VI.15": "Agrovide un klimats",
    "VI.16": "Bioloģiskā lauksaimniecība",
    "VI.17": "Natura 2000 un Ūdens pamatdirektīvas maksājumi",
    "VI.18": "Maksājumi apgabaliem ar dabas vai citiem specifiskiem ierobežojumiem",
    "VI.2": "Konsultāciju pakalpojumi un lauku saimniecību atbalsta pakalpojumi",
    "VI.21": "Sadarbība",
    "VI.24": "Atbalsts LEADER vietējai attīstībai",
    "VI.25": "Tehniskā palīdzība",
    "VI.4": "Ieguldījumi materiālajos aktīvos",
    "VI.5": "Dabas katastrofās cietušā lauksaimnieciskās ražošanas potenciāla atjaunošana",
    "VI.6": "Lauku saimniecību un darījumdarbības attīstība",
    "VI.8": "Ieguldījumi meža platību paplašināšanā un mežu dzīvotspējas uzlabošanā",
}
MAX_ITEMS = 300
NOTES = [
    (
        "Atbalsta saņēmēju saraksti ir LAD oficiāli publicēti dati. Uzņēmuma un saņēmēja sasaiste izdarīta "
        "pēc precīza nosaukuma un pašvaldības (projektu sarakstos pēc pasta indeksa), jo LAD nenorāda "
        "reģistrācijas numurus; neviennozīmīgi gadījumi nav sasaistīti."
    ),
    "Dati neietver ES fondu projektus (CFLA) un iepirkumus. Fiziskās personas netiek rādītas.",
    "Summas ir izmaksātais atbalsts (zivsaimniecībā — apstiprinātā projekta finansējums), nevis uzņēmuma ieņēmumi.",
]


def fold(value):
    """Accent-preserving comparison key: case-folded words without quotes or punctuation."""
    return " ".join(re.sub(r"[\W_]+", " ", (value or "").casefold()).split())


def amount(value):
    value = (value or "").replace(" ", "").replace(" ", "").replace(",", ".")
    if not value:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise ValueError("Invalid LAD amount") from error
    if not number.is_finite():
        raise ValueError("Invalid LAD amount")
    return number


def day(value):
    """ISO date from ``dd.mm.yyyy``, ``yyyy-mm-dd[ hh:mm:ss]`` or a datetime; None when empty."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    value = clean(value)
    if not value:
        return None
    for pattern, size in (("%d.%m.%Y", 10), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(value[:size], pattern).date().isoformat()
        except ValueError:
            pass
    raise ValueError("Invalid LAD date")


def classify(name, surname=None):
    """(form code, name) for a legal-person beneficiary, else (None, reason).

    A surname, a bare client number or a name without a legal-form prefix means a natural
    person (or an unidentifiable beneficiary): nothing about it is kept.
    """
    name = " ".join((name or "").split())
    if not name:
        return None, "empty"
    if (surname or "").strip():
        return None, "natural_person"
    if re.fullmatch(r"[\d ]+", name):
        return None, "client_number"
    code, _, rest = name.partition(" ")
    if code not in FORMS or not rest.strip():
        return None, "no_legal_form"
    return code, name


def _record_id(source, *parts):
    return f"{source}:{hashlib.sha1('|'.join(parts).encode()).hexdigest()[:16]}"


class _PaymentBlocks:
    """Beneficiary blocks of one list, folded into payment records in the file's row order.

    A block is one totals line (the beneficiary) and the measure lines under it. A block of a
    dropped beneficiary is kept only to skip its measure lines.
    """

    def __init__(self, source, period):
        self.source, self.period, self.layout = source, period, source["layout"]
        self.counters, self.records, self.seen, self.blocks = Counter(), [], Counter(), Counter()
        self.block = None

    def start(self, row):
        """Close the current block and open one for this totals line."""
        self.finish()
        form, value = classify(row[0], row[1])
        self.block = {
            "skip": form is None,
            "records": [],
            "published_total": self.layout["total"](row),
        }
        if form is None:
            self.counters[value] += 1
        else:
            self.block.update(form=form, name=value, municipality=row[self.layout["municipality"]])

    def add_measure(self, row, measure):
        if self.block is None:
            raise ValueError("LAD measure line without a beneficiary")
        if self.block["skip"]:
            return
        self.block["records"] += [
            self._payment(row, measure, *line) for line in self.layout["amounts"](row)
        ]

    def _payment(self, row, measure, fund, eu, national):
        block, layout, period = self.block, self.layout, self.period
        return {
            'source_key': self.source['key'], 'fund': fund, 'year': period['year'],
            'beneficiary_name': block['name'], 'form': block['form'], 'municipality': block['municipality'],
            'measure_code': measure, 'measure_name': MEASURES.get(measure),
            'objective': clean(row[layout['objective']]),
            'project_start': day(row[layout['start']]), 'project_end': day(row[layout['end']]),
            'eu_amount': eu, 'national_amount': national,
            'period_start': period['start'], 'period_end': period['end'],
        }  # fmt: skip

    def finish(self):
        """Count the current block and give its records stable IDs."""
        block = self.block
        if block is None or block["skip"]:
            return
        if self._total_differs(block):
            self.counters["totals_differ"] += 1
        self.blocks[(block["name"], block["municipality"])] += 1
        self.counters["beneficiaries"] += 1
        for record in block["records"]:
            key = (record['beneficiary_name'], record['municipality'], record['measure_code'],
                   record['objective'] or '', record['project_start'] or '', record['project_end'] or '',
                   record['fund'])  # fmt: skip
            self.seen[key] += 1
            record["id"] = _record_id(self.source["key"], *key, str(self.seen[key] - 1))
            self.records.append(record)

    @staticmethod
    def _total_differs(block):
        """True when the measure lines do not add up to the published total (5 cents tolerance)."""
        if block["published_total"] is None:
            return False
        total = sum(r["eu_amount"] + r["national_amount"] for r in block["records"])
        return abs(total - block["published_total"]) > Decimal("0.05")

    def mark_duplicate_names(self):
        """Flag records whose name and municipality open more than one block."""
        for record in self.records:
            record["duplicate_name"] = (
                self.blocks[(record["beneficiary_name"], record["municipality"])] > 1
            )


def parse_payments(rows, source, period):
    """Payment lines and counters from a beneficiary list, in the file's row order.

    ``rows`` is the CSV minus its header: per beneficiary one totals line (no measure code)
    followed by one line per measure. Natural persons and unidentifiable beneficiaries are
    dropped here. A name that opens more than one block cannot be told apart and is flagged.
    """
    layout = source["layout"]
    blocks = _PaymentBlocks(source, period)
    for row in rows:
        row = [cell.strip() for cell in row]
        if len(row) != layout["width"]:
            raise ValueError("Unexpected LAD column count")
        measure = row[layout["measure"]].rstrip(".")
        if measure:
            blocks.add_measure(row, measure)
        else:
            blocks.start(row)
    blocks.finish()
    blocks.mark_duplicate_names()
    return blocks.records, dict(blocks.counters)


def _eu_lines(row):
    """ELGF and ELFLA lines of one financial-year measure row: (fund, EU amount, national amount)."""
    eagf, eafrd, national = (amount(row[i]) or Decimal(0) for i in (8, 10, 12))
    lines = []
    if eagf:
        lines.append(("ELGF", eagf, Decimal(0)))
    if eafrd or national:
        lines.append(("ELFLA", eafrd, national))
    return lines


def _crisis_lines(row):
    """ELGF crisis support with the national subsidy paid on top of it."""
    eagf, subsidy = (amount(row[i]) or Decimal(0) for i in (7, 8))
    return [("ELGF", eagf, subsidy)] if eagf or subsidy else []


def _eu_total(row):
    parts = [amount(row[i]) for i in (9, 14)]
    return sum(p for p in parts if p is not None) if any(p is not None for p in parts) else None


LAYOUTS = {
    'eu_payments': {
        'width': 16, 'municipality': 3, 'measure': 4, 'objective': 5, 'start': 6, 'end': 7,
        'amounts': _eu_lines, 'total': _eu_total, 'header': 2, 'encoding': 'utf-16',
    },
    'crisis_aid': {
        'width': 10, 'municipality': 2, 'measure': 3, 'objective': 4, 'start': 5, 'end': 6,
        'amounts': _crisis_lines, 'total': lambda row: amount(row[9]), 'header': 2, 'encoding': 'utf-8-sig',
    },
}  # fmt: skip


def read_csv(body, kind):
    """Rows of a beneficiary list without its header lines; fails on an unexpected header."""
    layout = LAYOUTS[kind]
    text_ = body.decode(layout["encoding"])
    rows = [r for r in csv.reader(io.StringIO(text_), delimiter=";") if any(c.strip() for c in r)]
    header, rows = rows[: layout["header"]], rows[layout["header"] :]
    if len(header[-1]) != layout["width"] or any(len(r) != layout["width"] for r in rows[:50]):
        raise ValueError("Unexpected LAD list header")
    return rows


def ejzf_project(row):
    """Normalized EJZF (2014-2020) project from one CSV row; the vessel register number is dropped."""
    return {
        'number': clean(row[2]), 'name': row[0], 'measure': clean(row[3]), 'title': clean(row[4]),
        'project_start': day(row[5]), 'project_end': day(row[6]), 'public_funding': amount(row[8]),
        'eu_funding': amount(row[9]), 'eu_rate': None, 'postal_code': clean(row[10]), 'location': None,
        'municipality': None,
    }  # fmt: skip


def ejzaf_project(row):
    """Normalized EJZAF (2021-2027) project from one sheet row of the 15 published columns."""
    return {
        'number': clean(row[0]), 'name': str(row[1] or ''), 'measure': clean(row[3]), 'title': clean(row[4]),
        'project_start': day(row[6]), 'project_end': day(row[7]),
        'public_funding': amount(str(row[8])) if row[8] is not None else None, 'eu_funding': None,
        'eu_rate': amount(str(row[11])) if row[11] is not None else None, 'postal_code': None,
        'location': clean(row[13]), 'municipality': (clean(row[13]) or '').split(',')[-1].strip(),
    }  # fmt: skip


def parse_projects(projects, source_key):
    """Approved fisheries projects of legal persons; natural persons are dropped."""
    records, counters, seen = [], Counter(), set()
    for project in projects:
        form, name = classify(project["name"])
        if form is None:
            counters[name] += 1
            continue
        code, _, label = (project["measure"] or "").partition(" - ")
        record = {**project, 'id': f"{source_key}:{project['number']}", 'source_key': source_key,
                  'beneficiary_name': name, 'form': form, 'measure_code': code or None,
                  'measure_name': label or None, 'fund': 'EJZF' if source_key.endswith('ejzf') else 'EJZAF'}  # fmt: skip
        if not project["number"] or record["id"] in seen:
            raise ValueError("Missing or duplicate LAD project number")
        seen.add(record["id"])
        records.append(record)
    return records, dict(counters)


# --- Linking ---------------------------------------------------------------------


def postal_code(value):
    try:
        return f"LV-{int(float(value)):04d}"
    except (TypeError, ValueError):
        return None


class Companies:
    """Name index over the company register for exact, unique name + place matching."""

    def __init__(self, companies):
        self.by_name = defaultdict(list)
        for c in companies:
            full, kind = fold(c["name"]), fold(c.get("type_text"))
            keys = {full, fold(c.get("name_in_quotes"))}
            if kind and full.startswith(kind + " "):
                keys.add(full[len(kind) :].strip())
            place = fold((c.get("address") or "").split(",")[0])
            entry = {**c, "place": place, "postal": postal_code(c.get("index"))}
            for key in keys - {""}:
                self.by_name[key].append(entry)

    def match(self, form, name, municipality=None, postal=None):
        """(registration number, register type, method, note): one company or none."""
        allowed = FORMS.get(form)
        named = {
            c["registration_number"]: c
            for c in self.by_name.get(fold(name.partition(" ")[2]), ())
            if allowed is None or c["type"] in allowed
        }
        if not named:
            return None, None, None, "no_name_match"
        method, field, wanted = (
            ("name_postal_code", "postal", postal)
            if postal
            else ("name_municipality", "place", fold(municipality))
        )
        fits = [c for c in named.values() if wanted and c[field] == wanted]
        if len(fits) > 1:
            fits = [c for c in fits if c["status"] == "active"]
        if len(fits) == 1:
            return fits[0]["registration_number"], fits[0]["type"], method, None
        return None, None, None, "ambiguous" if fits else "place_differs"


def link(records, companies):
    """Add company number, register type and match method to each record; return outcome counts.

    Ambiguous names and names shared by several list blocks stay unlinked.
    """
    index = companies if isinstance(companies, Companies) else Companies(companies)
    counts = Counter()
    for r in records:
        if r.get("duplicate_name"):
            number = kind = method = None
            note = "duplicate_name"
        else:
            number, kind, method, note = index.match(
                r["form"],
                r["beneficiary_name"],
                r.get("municipality"),
                r.get("postal_code"),
            )
        r.update(company_number=number, legal_form=kind, match_method=method, match_note=note,
                 sole_trader=r['form'] == SOLE_TRADER)  # fmt: skip
        counts[method or note] += 1
    return dict(counts)


# --- Read side ---------------------------------------------------------------------


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('lad_support_payments') IS NOT NULL AND to_regclass('lad_support_sources') IS NOT NULL AND to_regclass('lad_fisheries_projects') IS NOT NULL"
            )
        ).scalar()
    )


def _visible():
    """Row filter: sole traders are withheld in company-only mode."""
    return "" if person_publication_enabled() else " AND NOT sole_trader"


def support_count(conn, registration_number):
    """Payment and project records linked to this exact number; None when nothing is imported."""
    if not tables_available(conn):
        return None
    return conn.execute(
        text(
            f"""SELECT (SELECT count(*) FROM lad_support_payments WHERE company_number=:reg{_visible()})
            + (SELECT count(*) FROM lad_fisheries_projects WHERE company_number=:reg{_visible()})"""
        ),
        {"reg": registration_number},
    ).scalar_one()


def _iso(value):
    return value.isoformat() if value else None


def _number(value):
    return float(value) if value is not None else None


def _source_view(row):
    return {
        'key': row['source_key'], 'title': row['title'], 'publisher': row['publisher'], 'kind': row['kind'],
        'dataset_url': row['dataset_url'], 'resource_url': row['resource_url'], 'licence_id': row['licence_id'],
        'year': row['year'], 'period_label': row['period_label'], 'period_start': _iso(row['period_start']),
        'period_end': _iso(row['period_end']), 'partial': row['partial'],
        'source_modified_at': _iso(row['source_modified_at']), 'acquired_at': row['acquired_at'].isoformat(),
        'row_count': row['row_count'],
    }  # fmt: skip


def _json_values(row):
    """One stored row as plain JSON values."""

    def plain(value):
        if hasattr(value, "isoformat"):
            return _iso(value)
        return _number(value) if isinstance(value, Decimal) else value

    return {key: plain(value) for key, value in row.items()}


def _support_sources(conn):
    query = text("SELECT * FROM lad_support_sources ORDER BY year, source_key")
    return [_source_view(row) for row in conn.execute(query).mappings()]


def _yearly_totals(conn, registration_number):
    rows = conn.execute(
        text(f"""SELECT source_key,year,fund,sum(eu_amount) eu,sum(national_amount) national,count(*) lines
        FROM lad_support_payments WHERE company_number=:reg{_visible()} GROUP BY 1,2,3 ORDER BY 2,1,3"""),
        {"reg": registration_number},
    ).mappings()
    return [
        {
            "source": row["source_key"],
            "year": row["year"],
            "fund": row["fund"],
            "eu_amount": _number(row["eu"]),
            "national_amount": _number(row["national"]),
            "lines": row["lines"],
        }
        for row in rows
    ]


def _measure_totals(conn, registration_number):
    rows = conn.execute(
        text(f"""SELECT source_key,fund,measure_code,measure_name,sum(eu_amount) eu,sum(national_amount) national
        FROM lad_support_payments WHERE company_number=:reg{_visible()}
        GROUP BY 1,2,3,4 ORDER BY sum(eu_amount)+sum(national_amount) DESC, 3"""),
        {"reg": registration_number},
    ).mappings()
    return [
        {
            "source": row["source_key"],
            "fund": row["fund"],
            "measure_code": row["measure_code"],
            "measure_name": row["measure_name"],
            "eu_amount": _number(row["eu"]),
            "national_amount": _number(row["national"]),
        }
        for row in rows
    ]


def _payments(conn, registration_number):
    rows = conn.execute(
        text(f"""SELECT id,source_key AS source,fund,year,beneficiary_name,municipality,measure_code,measure_name,
            objective,project_start,project_end,eu_amount,national_amount,match_method
        FROM lad_support_payments WHERE company_number=:reg{_visible()}
        ORDER BY year DESC, eu_amount+national_amount DESC, id LIMIT :limit"""),
        {"reg": registration_number, "limit": MAX_ITEMS},
    ).mappings()
    return [_json_values(row) for row in rows]


def _fisheries(conn, registration_number):
    """Every fisheries project counted and summed, with the largest listed."""
    rows = conn.execute(
        text(f"""SELECT id,source_key AS source,fund,beneficiary_name,measure_code,measure_name,title,
            project_start,project_end,public_funding,eu_funding,eu_rate,location,match_method
        FROM lad_fisheries_projects WHERE company_number=:reg{_visible()}
        ORDER BY public_funding DESC NULLS LAST, id LIMIT :limit"""),
        {"reg": registration_number, "limit": MAX_ITEMS},
    ).mappings()
    items = [_json_values(row) for row in rows]
    count, funding = conn.execute(
        text(
            f"SELECT count(*),sum(public_funding) FROM lad_fisheries_projects WHERE company_number=:reg{_visible()}"
        ),
        {"reg": registration_number},
    ).one()
    return {"count": count, "public_funding": _number(funding), "items": items}


def company_support(registration_number):
    """Support received under one exact registration number, as clean JSON with provenance."""
    require_publication()
    with engine().connect() as conn:
        if not tables_available(conn):
            return {
                'available': False, 'registration_number': registration_number, 'total': 0,
                'years': [], 'funds': [], 'items': [],
                'fisheries': {'count': 0, 'public_funding': None, 'items': []},
                'sources': [], 'notes': NOTES,
            }  # fmt: skip
        sources = _support_sources(conn)
        years = _yearly_totals(conn, registration_number)
        measures = _measure_totals(conn, registration_number)
        payments = _payments(conn, registration_number)
        fisheries = _fisheries(conn, registration_number)
    return {
        "available": True,
        "registration_number": registration_number,
        "total": sum(year["lines"] for year in years) + fisheries["count"],
        "years": years,
        "measures": measures,
        "items": payments,
        "fisheries": fisheries,
        "sources": sources,
        "notes": NOTES,
    }
