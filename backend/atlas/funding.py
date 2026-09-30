"""CFLA project-level funding, payments and contracts, joined by explicit source IDs."""
import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb
from sqlalchemy import text
from fastapi import HTTPException
from .db import engine, psycopg_url
from .domain import clean, search_text

PROGRAMS = {
 '1420': ('2014–2020','4ce3df9e-b3c4-4373-af8c-afb1dc6a9a61'),
 '2127': ('2021–2027','bfa55ed7-f58c-48c4-bf8e-cb7ff4f12b05'),
 'af': ('Atveseļošanas fonds','588f2204-ad9a-4576-bdf0-23cf5ca0bed0'),
}

# Official CFLA child resources, verified in the CC0 catalogue on 2026-09-30.
# The payment feed identifies projects, not individual payees.
EVIDENCE_RESOURCES = {
 '1420': {'payments':'8ce38e54-41ee-4532-972d-ddb5df190323','contracts':'3eb18493-11bf-495c-b609-40fea4a27244'},
 '2127': {'payments':'b4a9c3e9-4202-417f-b825-a2824e9f471b','contracts':'ce976d97-e701-42a0-8cb5-b2569c640186'},
 'af': {'payments':'69b685a4-9b44-4664-b1ba-0ffed7addfbd','contracts':'9fd9a783-325f-46e0-b699-26eea3f85fe4'},
}

def evidence_source(program,kind):
    base=f'https://data.gov.lv/dati/dataset/{PROGRAMS[program][1]}'
    resource=EVIDENCE_RESOURCES.get(program,{}).get(kind)
    return f'{base}/resource/{resource}' if resource else base

def amount(value):
    if value is None or not str(value).strip(): return None
    try:
        n=Decimal(str(value).replace('\u00a0','').replace(' ','').replace(',','.'))
        if not n.is_finite(): raise ValueError('Nonfinite amount')
        return n
    except InvalidOperation as exc: raise ValueError('Invalid source amount') from exc

def public_amount(value):
    n=amount(value)
    return float(n) if n is not None else None

def source_date(value):
    s=clean(value)
    if not s: return None
    for fmt in ('%Y-%m-%d','%d.%m.%Y','%d.%m.%Y.'):
        try: return datetime.strptime(s[:10] if fmt=='%Y-%m-%d' else s,fmt).date().isoformat()
        except ValueError: pass
    raise ValueError('Invalid source date')

def first(row,*keys):
    return next((row[k] for k in keys if clean(row.get(k)) is not None),None)

def project_key(program,number):
    return hashlib.sha256(f'{program}:{number}'.encode()).hexdigest()[:24]

def project_record(program,row,observed):
    number=clean(row.get('ProjektaNumurs'));title=clean(row.get('ProjektaNosaukums'))
    if not number or not title: raise ValueError('Project lacks its source identity or title')
    source_updated=source_date(row.get('PedejasDatuAtjauninasanasDatums'))
    observed_day=datetime.fromisoformat(observed).date().isoformat()
    latest_possible=min(observed_day,datetime.now(timezone.utc).date().isoformat())
    updated=source_updated if source_updated and source_updated<=latest_possible else None
    return {
      'id':project_key(program,number),'number':number,'name':title,'program':program,'program_label':PROGRAMS[program][0],
      'status':clean(row.get('ProjektaStatuss')),
      'start':source_date(first(row,'ProjektaIeviesanasSakumaDatums','SakumaDatums')),
      'end':source_date(first(row,'ProjektaIeviesanasBeiguDatums','BeiguDatums')),
      'agreement_signed_on':source_date(row.get('LigumaNoslegsanasDatums')),
      'updated_at':updated,'source_updated_at':source_updated,
      'total_cost':public_amount(first(row,'ProjektaKopejasIzmaksas','KopejaisFinansejums')),
      'eu_funding':public_amount(first(row,'ProjektamPieskirtaisESFonduLidzfinansejums','EsFonduLidzfinansejums')),
      'currency':'EUR','fund':clean(first(row,'Fonds','EsFonds')),
      'description':clean(first(row,'KopsavilkumsKasPublicejamsEiropasSavienibasfondutimeklavietne','ProjektaMerkis','Kopsavilkums')),
      'source_url':f'https://data.gov.lv/dati/dataset/{PROGRAMS[program][1]}', 'snapshot_at':observed,
    }

def read_rows(path,required):
    if not path.is_file(): raise ValueError(f'Missing required file: {path.name}')
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not required.issubset(reader.fieldnames or []): raise ValueError(f'Changed schema: {path.name}')
        rows=list(reader)
    if not rows: raise ValueError(f'Empty file: {path.name}')
    return rows

def import_funding(folder):
    folder=Path(folder)
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(621913)')
        companies=dict(conn.execute("SELECT registration_number,coalesce(nullif(data->>'name_in_quotes',''),name) FROM companies").fetchall())
        projects={};participants=set();payments=[];contracts=[]
        for program in PROGRAMS:
            paths={kind:folder/f'es_fondi_{kind}_{program}.csv' for kind in ('saraksts','partneri','maksajumi','ligumi')}
            observed=datetime.fromtimestamp(min(p.stat().st_mtime for p in paths.values()),timezone.utc).isoformat()
            rows=read_rows(paths['saraksts'],{'ProjektaNumurs','ProjektaNosaukums','IesniedzejaRegNo'})
            by_number={}
            for row in rows:
                p=project_record(program,row,observed);key=p['id']
                if key in projects: raise ValueError('Duplicate project ID; source needs review')
                reg=clean(row.get('IesniedzejaRegNo'))
                p['recipient']= {'registration_number':reg,'name':companies[reg]} if reg in companies else None
                p['payment_count']=0;p['payments_total']=None;p['last_payment_at']=None
                projects[key]=p;by_number[p['number']]=key
                if reg in companies: participants.add((key,reg,'recipient'))
            for row in read_rows(paths['partneri'],{'ProjektaNumurs','RegNr'}):
                key=by_number.get(clean(row.get('ProjektaNumurs')));reg=clean(row.get('RegNr'))
                if key and reg in companies: participants.add((key,reg,'partner'))
            sums={};payment_valid={}
            for index,row in enumerate(read_rows(paths['maksajumi'],{'ProjektaNumurs','Datums','Summa'})):
                key=by_number.get(clean(row.get('ProjektaNumurs')))
                if not key: raise ValueError('Payment refers to a missing project')
                value=amount(row['Summa']);at=source_date(row['Datums'])
                payments.append((key,index,at,value))
                p=projects[key];p['payment_count']+=1
                payment_valid[key]=payment_valid.get(key,True) and value is not None
                if value is not None: sums[key]=sums.get(key,Decimal(0))+value
                if at and (not p['last_payment_at'] or at>p['last_payment_at']): p['last_payment_at']=at
            for key,value in sums.items():
                if payment_valid[key]:projects[key]['payments_total']=float(value)
            seen=set()
            for row in read_rows(paths['ligumi'],{'ProjektaNumurs','IzpilditajaRegNo','IepirkumaProcedurasIdentifikacijasNr'}):
                key=by_number.get(clean(row.get('ProjektaNumurs')))
                if not key: raise ValueError('Contract refers to a missing project')
                reg=clean(row.get('IzpilditajaRegNo'))
                signature=hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                if signature in seen:continue
                seen.add(signature)
                contracts.append((key,signature,Jsonb({
                  'reference':clean(row.get('IepirkumaProcedurasIdentifikacijasNr')),
                  'procedure':clean(row.get('IepirkumaProcedurasVeids')),
                  'date':source_date(row.get('LemumaPublicesanasDatums')),
                  'amount':public_amount(first(row,'SummaBezPvn','UzProjektuAttiecinamaSummaBezPvn')),
                  'amount_scope':'contract' if 'SummaBezPvn' in row else 'project_share',
                  'contractor':{'registration_number':reg,'name':companies[reg]} if reg in companies else None,
                })))
                if reg in companies:participants.add((key,reg,'contractor'))
        for name in ('funding_projects','funding_participants','funding_payments','funding_contracts'):
            conn.execute(f'DROP TABLE IF EXISTS {name}_next')
        conn.execute('CREATE TABLE funding_projects_next(id text PRIMARY KEY,program text,search_text text, data jsonb NOT NULL)')
        conn.execute('CREATE TABLE funding_participants_next(project_id text,company_number text,role text,PRIMARY KEY(project_id,company_number,role))')
        conn.execute('CREATE TABLE funding_payments_next(project_id text,row_id integer,paid_on date,amount numeric,PRIMARY KEY(project_id,row_id))')
        conn.execute('CREATE TABLE funding_contracts_next(project_id text,source_id text,data jsonb,PRIMARY KEY(project_id,source_id))')
        related={r[0] for r in participants}
        # Publish only projects linked to at least one locally registered company/institution.
        with conn.cursor().copy('COPY funding_projects_next FROM STDIN') as cp:
            for key,p in projects.items():
                if key in related:cp.write_row((key,p['program'],search_text(p['name']+' '+p['number']+' '+(p['recipient'] or {}).get('name','')),Jsonb(p)))
        for name,rows in [('funding_participants',sorted(participants)),('funding_payments',payments),('funding_contracts',contracts)]:
            with conn.cursor().copy(f'COPY {name}_next FROM STDIN') as cp:
                for row in rows:
                    if row[0] in related:cp.write_row(row)
        conn.execute('CREATE INDEX ON funding_projects_next USING gin(search_text gin_trgm_ops)')
        conn.execute('CREATE INDEX ON funding_participants_next(company_number,project_id)')
        old=conn.execute("SELECT to_regclass('funding_projects')").fetchone()[0]
        count=conn.execute('SELECT count(*) FROM funding_projects_next').fetchone()[0]
        if not count or (old and count<conn.execute('SELECT count(*) FROM funding_projects').fetchone()[0]*.9):raise ValueError('Unexpected project coverage drop')
        for name in ('funding_projects','funding_participants','funding_payments','funding_contracts'):
            conn.execute(f'DROP TABLE IF EXISTS {name}')
            conn.execute(f'ALTER TABLE {name}_next RENAME TO {name}')
            conn.execute(f'ANALYZE {name}')
    return {'projects':count,'company_roles':len(participants),'payments':len(payments),'contracts':len(contracts)}

def ready(c):
    if not c.execute(text("SELECT to_regclass('funding_projects')")).scalar():raise HTTPException(503,'Finansējuma dati īslaicīgi nav pieejami.')

def search(q='',program='',company='',role='',limit=20,offset=0):
    from .discovery import literal
    if not company and re.fullmatch(r'[0-9]{11}',q.strip()): company=q.strip();q=''
    clauses=[];params={'limit':limit,'offset':offset}
    if q.strip():
        clauses.append("(p.search_text LIKE :q ESCAPE '\\' OR EXISTS (SELECT 1 FROM funding_participants fp JOIN companies c ON c.registration_number=fp.company_number WHERE fp.project_id=p.id AND (c.search_name LIKE :q ESCAPE '\\' OR c.registration_number=:reg)))")
        params.update(q='%'+literal(q.strip())+'%',reg=q.strip())
    if program:clauses.append('p.program=:program');params['program']=program
    if company:
        clauses.append('EXISTS (SELECT 1 FROM funding_participants fp WHERE fp.project_id=p.id AND fp.company_number=:company'+(' AND fp.role=:role' if role else '')+')')
        params.update(company=company,role=role)
    where=' AND '.join(clauses) or 'TRUE'
    with engine().connect() as c:
        ready(c)
        total=c.execute(text(f'SELECT count(*) FROM funding_projects p WHERE {where}'),params).scalar_one()
        rows=c.execute(text(f"SELECT p.data, ARRAY(SELECT role FROM funding_participants WHERE project_id=p.id AND company_number=:company) AS roles FROM funding_projects p WHERE {where} ORDER BY p.data->>'updated_at' DESC NULLS LAST,p.id LIMIT :limit OFFSET :offset"),{**params,'company':company}).mappings()
        items=[{**r['data'],'roles':r['roles']} for r in rows]
        matched=c.execute(text("SELECT registration_number,coalesce(nullif(data->>'name_in_quotes',''),name) AS name FROM companies WHERE registration_number=:company"),{'company':company}).mappings().first() if company else None
        return {'items':items,'total':total,'limit':limit,'offset':offset,'matched_company':dict(matched) if matched else None}

def detail(reference,kind='payments',limit=20,offset=0):
    with engine().connect() as c:
        ready(c)
        project=c.execute(text('SELECT data FROM funding_projects WHERE id=:id'),{'id':reference}).scalar()
        if not project:raise HTTPException(404,'Projekts nav atrasts.')
        params={'id':reference,'limit':limit,'offset':offset}
        payments=c.execute(text('SELECT paid_on AS date, amount FROM funding_payments WHERE project_id=:id ORDER BY paid_on DESC NULLS LAST,row_id LIMIT :limit OFFSET :offset'),params).mappings()
        contracts=c.execute(text("SELECT data FROM funding_contracts WHERE project_id=:id ORDER BY data->>'date' DESC NULLS LAST,source_id LIMIT :limit OFFSET :offset"),params).scalars()
        participants=c.execute(text("SELECT f.company_number AS registration_number,coalesce(nullif(c.data->>'name_in_quotes',''),c.name) AS name, f.role FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number WHERE project_id=:id AND role!='contractor' ORDER BY role,name"),params).mappings()
        contract_total=c.execute(text('SELECT count(*) FROM funding_contracts WHERE project_id=:id'),params).scalar_one()
        return {**project,'participants':[dict(r) for r in participants], 'payments':{'items':[dict(r) for r in payments],'total':project['payment_count']},
                'contracts':{'items':list(contracts),'total':contract_total}, 'limit':limit,'offset':offset}


def trail(reference,limit=10,offset=0):
    """Exact-ID evidence links; no inferred transfers between participants."""
    with engine().connect() as c:
        c.execute(text('SET TRANSACTION READ ONLY'))
        c.execute(text("SET LOCAL statement_timeout = '8s'"))
        ready(c)
        project=c.execute(text('SELECT data FROM funding_projects WHERE id=:id'),{'id':reference}).scalar()
        if not project:raise HTTPException(404,'Projekts nav atrasts.')
        params={'id':reference,'limit':limit,'offset':offset}
        participant_total=c.execute(text('SELECT count(DISTINCT f.company_number) FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number WHERE f.project_id=:id'),params).scalar_one()
        participants=c.execute(text("""
            SELECT f.company_number AS registration_number,
              coalesce(nullif(c.data->>'name_in_quotes',''),c.name) AS name,
              array_agg(DISTINCT f.role ORDER BY f.role) AS roles
            FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number
            WHERE f.project_id=:id GROUP BY f.company_number,c.name,c.data
            ORDER BY bool_or(f.role='recipient') DESC,bool_or(f.role='partner') DESC,name,f.company_number
            LIMIT :limit OFFSET :offset
        """),params).mappings().all()
        contract_total=c.execute(text('SELECT count(*) FROM funding_contracts WHERE project_id=:id'),params).scalar_one()
        payment_dates=c.execute(text('SELECT min(paid_on) AS first,max(paid_on) AS last,count(*) AS count FROM funding_payments WHERE project_id=:id'),params).mappings().one()
    return {
        'project_id':reference,'project_number':project['number'],'program_label':project['program_label'],
        'fund':project.get('fund'),'start':project.get('start'),'end':project.get('end'),
        'agreement_signed_on':project.get('agreement_signed_on'),
        'budget':{'total_cost':project.get('total_cost'),'eu_funding':project.get('eu_funding'),'currency':'EUR'},
        'payments':{'total':payment_dates['count'],'amount':project.get('payments_total'),
                    'first':payment_dates['first'],'last':payment_dates['last'],'payee_identified':False},
        'contracts':{'total':contract_total,'amounts_are_payments':False},
        'participants':{'items':[dict(row) for row in participants],'total':participant_total,'limit':limit,'offset':offset},
        'sources':{'project':project['source_url'],'participants':project['source_url'],
                   'payments':evidence_source(project['program'],'payments'),
                   'contracts':evidence_source(project['program'],'contracts')},
        'snapshot_at':project['snapshot_at'],
        'note':'Projekta budžets, ES līdzfinansējums, līgumu summas un projekta maksājumi nav saskaitāmi. '
               'CFLA maksājumu ieraksti neidentificē katra partnera vai izpildītāja saņemto summu. '
               'Uzņēmumu lomas sasaistītas tikai pēc avota reģistrācijas numura.',
    }

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source_dir')
    print(json.dumps(import_funding(parser.parse_args().source_dir),indent=2))
