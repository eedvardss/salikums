"""Reusable business services for REST and MCP. PostgreSQL only."""
from collections import defaultdict
from sqlalchemy import text
from .person_enrichment import ownership_percentages, role_dates
from .db import engine
from .people import present_people, name_aliases, display_name, person_reference
from .person_service import get_person as _get_person
from .person_search import search_people as _search_people
from .person_discovery import search_person_directory as _search_person_directory
from .person_lookup import PersonNotFound
from .identity_store import company_resolutions
from .domain import clean, number, search_text, latest_reports, financial_view, person_node_id
from .professional_service import (
    ProfessionalNotFound,
    search_professionals as _search_professionals,
    get_professional as _get_professional,
    get_professional_matches as _get_professional_matches,
)
from .publication import require_publication
from .wages import wage_history, QUARTERLY_TAX

ANNUAL_TAX="pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata"
TITLES={
 "register_name_history":"Iepriekšējie nosaukumi", "equity_capitals":"Pamatkapitāls", "area_of_activity":"Darbības jomas",
 "liquidations":"Likvidācijas", "suspensions_prohibitions":"Darbības apturēšana un aizliegumi", "securing_measures":"Nodrošinājumi",
 "insolvency_legal_person_proceeding":"Maksātnespējas procesi", "special_statuses":"Īpašie statusi", "sanctions":"Sankciju ieraksti",
 "farm_land":"Lauksaimniecības zeme", "memorandum_date":"Dibināšanas dokumenti", "religious_affiliations":"Reliģiskā piederība",
 "areas_of_activity_of_associations_foundations":"Biedrības darbības jomas", "political_parties":"Politiskās partijas",
 "arbitration_list":"Šķīrējtiesu reģistrs", "arbitration_members":"Šķīrējtiesu sastāvs", "akf_data":"Ārvalstu komersanta filiāle",
 "property_investment_appraisers_list":"Mantiskā ieguldījuma vērtētāji", "pdb_samaksato_nodoklu_kopsummas_cet":"VID ceturkšņu nodokļi",
 "pdb_saimndarbibaaptureta_odata":"VID apturēta saimnieciskā darbība", "deminimis":"De minimis atbalsts",
 "ppi_public_persons_institutions":"Publisko personu iestādes", "ppi_delegated_entities":"Deleģētie uzdevumi",
 "members_joint_owners":"Dalībnieku kopīpašums", "stockholders_joint_owners":"Akcionāru kopīpašums", "reorganizations":"Reorganizācijas",
 "eis_contracts":"Publisko iepirkumu līgumi", "eu_projects":"ES fondu projekti",
}

class CompanyNotFound(Exception): pass

def industry_label(code, classification=None):
    # The annual VID snapshot does not identify the NACE revision. A tax
    # year alone cannot establish it: older rows may have been recoded.
    if not code or classification != "NACE 2.1": return None
    return _industry_labels().get(code.replace(".",""))

from functools import lru_cache
@lru_cache
def _industry_labels():
    import csv
    from importlib.resources import files
    with files("atlas").joinpath("data/nace.csv").open(encoding="utf-8-sig",newline="") as f:
        return {r["Kods"].replace(".",""):r["Nosaukums"] for r in csv.DictReader(f)}

def date_key(value):
    from datetime import datetime
    value=clean(value) or ""
    for fmt in ("%d.%m.%Y","%Y-%m-%d"):
        try: return datetime.strptime(value,fmt).isoformat()
        except ValueError: pass
    return value

def snapshot(conn):
    return dict(conn.execute(text("SELECT observed_at,counts,sources FROM snapshots WHERE id=1")).mappings().one())

def company_summary(row):
    return {k:row[k] for k in ("registration_number","name","status","address","registered_on")}

def search_companies(q,limit=20,offset=0):
    require_publication()
    q=(q or "").strip()[:200];limit=max(1,min(int(limit),50));offset=max(0,min(int(offset),10000))
    if not q: return {"items":[],"total":0,"limit":limit,"offset":offset}
    # Escape LIKE metacharacters: queries are literal user input, never SQL patterns.
    term=search_text(q).replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
    condition="(registration_number = :exact OR registration_number LIKE :reg_prefix OR search_name LIKE :pattern ESCAPE '\\')"
    params={"exact":q,"core_exact":q.casefold(),"reg_prefix":q+"%" if q.isdigit() else "__never_registration__","pattern":f"%{term}%","prefix":f"{term}%","limit":limit,"offset":offset}
    with engine().connect() as conn:
        total=conn.execute(text(f"SELECT count(*) FROM companies WHERE {condition}"),params).scalar_one()
        rows=conn.execute(text(f"SELECT * FROM companies WHERE {condition} ORDER BY CASE WHEN status='active' THEN 0 ELSE 1 END, registration_number=:exact DESC, lower(coalesce(data->>'name_in_quotes',''))=:core_exact DESC, search_name LIKE :prefix ESCAPE '\\' DESC,length(name),name,registration_number LIMIT :limit OFFSET :offset"),params).mappings()
        return {"items":[company_summary(r) for r in rows],"total":total,"limit":limit,"offset":offset}

def get_company(registration_number):
    # Both role groups and supplemental registry rows can identify people.
    # Deny the whole response instead of incompletely redacting selected fields.
    require_publication(person=True)
    with engine().connect() as conn:
        row=conn.execute(text("SELECT * FROM companies WHERE registration_number=:reg"),{"reg":registration_number}).mappings().first()
        if row is None: raise CompanyNotFound(registration_number)
        records=defaultdict(list)
        for r in conn.execute(text("SELECT table_name,data FROM source_records WHERE company_number=:reg ORDER BY table_name,source_id"),{"reg":registration_number}).mappings(): records[r["table_name"]].append(r["data"])
        reports=[dict(r) for r in conn.execute(text("SELECT metadata,income,balance,cash_flow FROM financial_reports WHERE company_number=:reg ORDER BY year DESC"),{"reg":registration_number}).mappings()]
        provenance=snapshot(conn)
        resolutions=company_resolutions(conn, registration_number)
        funding_count=None
        if conn.execute(text("SELECT to_regclass('funding_participants')")).scalar():
            funding_count=conn.execute(text('SELECT count(DISTINCT project_id) FROM funding_participants WHERE company_number=:reg'),{'reg':registration_number}).scalar_one()
    d=row["data"];company=company_summary(row)
    tax=sorted(records[ANNUAL_TAX],key=lambda r:number(r.get("Taksacijas_gads")) or 0,reverse=True)
    industry=clean(tax[0].get("Pamatdarbibas_NACE_kods")) if tax else None
    company.update({"industry_label":industry_label(industry),"industry_classification":None,"terminated_on":clean(d.get("terminated")),"closed_on":clean(d.get("closed")),"legal_form":d.get("type_text"),"register":d.get("regtype_text"),"sepa":d.get("sepa"),"industry":industry,"raw":d})
    people={
        "officers":[{"id":str(r["id"]),"name":r["name"] or "Nosaukums avotā nav norādīts","position":r.get("position"),"representation":r.get("rights_of_representation_type"),"since":r.get("registered_on"),"raw":r} for r in records["officers"]],
        "members":[{"id":str(r["id"]),"name":r["name"] or "Nosaukums avotā nav norādīts","registration_number":clean(r.get("legal_entity_registration_number")) if r.get("entity_type")=="LEGAL_ENTITY" else None,"shares":number(r.get("number_of_shares")),"nominal_value":number(r.get("share_nominal_value")),"currency":r.get("share_currency"),"since":r.get("date_from"),"kind":table,"raw":r} for table in ("members","stockholders") for r in records[table]],
        "beneficial_owners":[{"id":str(r["id"]),"name":" ".join(filter(None,[r.get("forename"),r.get("surname")])),"nationality":r.get("nationality"),"since":r.get("registered_on"),"raw":r} for r in records["beneficial_owners"]],
    }
    percentages = ownership_percentages(records)
    for kind, values in people.items():
        for person in values:
            person.update(role_dates(person['raw']))
            person['ownership_percent'] = percentages.get(person['id']) if kind == 'members' and person.get('kind') == 'members' else None
    people["groups"] = present_people(people, resolutions)
    taxes=[{"year":r["Taksacijas_gads"],"total_paid":number(r.get("Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR"),1000),"personal_income_tax":number(r.get("Taja_skaita_IIN"),1000),"social_insurance":number(r.get("Taja_skaita_VSAOI"),1000),"employees":number(r.get("Videjais_nodarbinato_personu_skaits_cilv")),"industry":clean(r.get("Pamatdarbibas_NACE_kods")),"raw":r} for r in tax]
    rating=None
    if records["reitings_uznemumi"]:
        r=records["reitings_uznemumi"][-1];rating={"value":r.get("Reitings"),"description":r.get("Skaidrojums"),"date":r.get("Informacijas_atjaunosanas_datums")}
    vat=None
    if records["pdb_pvnmaksataji_odata"]:
        r=max(records["pdb_pvnmaksataji_odata"],key=lambda x:(str(x.get("Aktivs")).strip().lower()=="ir", date_key(x.get("Registrets"))));vat={"number":str(r.get("Numurs")),"active":str(r.get("Aktivs")).strip().lower() in ("true","1","1.0","jā","ja","ir"),"registered_on":clean(r.get("Registrets")),"excluded_on":clean(r.get("Izslegts")),"raw":r}
    separately={"officers","members","stockholders","beneficial_owners",ANNUAL_TAX,"reitings_uznemumi","pdb_pvnmaksataji_odata"}
    source_by_name={s["name"]:s for s in provenance["sources"]}
    sections=[{"id":table,"title":TITLES.get(table,table),"source":source_by_name.get(table,{}).get("url","https://data.gov.lv"),"rows":rows} for table,rows in records.items() if rows and table not in separately]
    if len(records["pdb_pvnmaksataji_odata"])>1:
        sections.append({"id":"vat_history","title":"PVN reģistrācijas vēsture","source":source_by_name.get("pdb_pvnmaksataji_odata",{}).get("url","https://data.gov.lv"),"rows":records["pdb_pvnmaksataji_odata"]})
    financials=[financial_view(r) for r in latest_reports(reports)]
    relevant={"register",*(records.keys())}
    if reports: relevant.update(("financial_statements","income_statements","balance_sheets","cash_flow_statements"))
    wages=wage_history(records[ANNUAL_TAX],records[QUARTERLY_TAX],provenance['observed_at'].isoformat(),provenance['sources'])
    return {"funding_count":funding_count,"company":company,"financials":financials,"people":people,"taxes":taxes,"wages":wages,"rating":rating,"vat":vat,"sections":sections,
        "sources":[s for s in provenance["sources"] if s["name"] in relevant],
        "coverage":{"snapshot_at":provenance["observed_at"].isoformat(),"financial_count":len(financials),"notes":[
            "Faila datums ir vietējās avota kopijas datums, nevis apliecinājums par aktuālo stāvokli.",
            "Tukšs lauks nozīmē, ka šajā avota kopijā nav datu. Publicēta nulle tiek saglabāta.",
            "Individuālie un konsolidētie pārskati netiek summēti. Vienam periodam un veidam izmantota jaunākā iesniegtā versija.",
            "Vēsturiskie LVL pārskati nav pārrēķināti EUR. Nezināms mērogs netiek minēts.",
            "VID darbinieku vidējais skaits un UR gada pārskata darbinieki ir atšķirīgi rādītāji.",
            "Bruto algas aplēse izmanto tā paša VID perioda samaksātās VSAOI, standarta kopējo iemaksu likmi un vidējo nodarbināto skaitu. Tie nav uzņēmuma deklarētie algu dati; mazāk nekā 3 nodarbinātajiem aplēse netiek rādīta.",
            "NACE kods saglabāts no VID avota. Klasifikatora versija nav norādīta, tādēļ nozares nosaukums netiek minēts pēc citas versijas vārdnīcas.",
            "Pašreizējā kopijā VID gada nodokļi aptver 2023.–2024. gadu; ceturkšņi — 2025. IV līdz 2026. II.",
            "Personu lomas apvienotas pēc vārda un sakrītošiem daļējiem identifikācijas datiem. Tā nav oficiāli apstiprināta identitāte; nepietiekamas vai pretrunīgas sakritības paliek atsevišķi.",
            "Ierakstu neesamība risku reģistrā nav apliecinājums risku neesamībai.",
        ]}}

def get_relationships(registration_number, depth=1):
    require_publication(person=True)
    from .relationship_network import GraphSource, expand_network
    with engine().connect() as conn:
        company = conn.execute(text("SELECT name FROM companies WHERE registration_number=:reg"),
                               {"reg": registration_number}).mappings().first()
        if company is None:
            raise CompanyNotFound(registration_number)
        root = {"id": f"company:{registration_number}", "label": company["name"],
                "type": "company", "registration_number": registration_number, "person_ref": None}
        return expand_network(root, GraphSource(conn).neighbors, depth)

def health():
    with engine().connect() as conn:
        s=snapshot(conn)
    return {"status":"ok","companies":s["counts"]["companies"],"snapshot_at":s["observed_at"].isoformat()}


def search_people(q, limit=20, offset=0):
    require_publication(person=True)
    return _search_people(q, limit, offset)


def get_person(reference, limit=20, offset=0, candidate_offset=0):
    # This response includes professional_matches even for a UR role profile.
    require_publication(person=True, professional=True)
    return _get_person(reference, limit, offset, candidate_offset)


def search_person_directory(q, limit=20, offset=0):
    # Directory results combine UR roles with professional profiles and matches.
    require_publication(person=True, professional=True)
    return _search_person_directory(q, limit, offset)


def search_professionals(q, limit=20, offset=0):
    require_publication(person=True, professional=True)
    return _search_professionals(q, limit, offset)


def get_professional(reference, limit=50, affiliation_offset=0, credential_offset=0, history_offset=0):
    require_publication(person=True, professional=True)
    return _get_professional(reference, limit, affiliation_offset, credential_offset, history_offset)


def get_professional_matches(reference, limit=20, offset=0):
    require_publication(person=True, professional=True)
    return _get_professional_matches(reference, limit, offset)
