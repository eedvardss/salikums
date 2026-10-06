"""Indexed company discovery. All financial filters use one calendar year, individual EUR reports."""
from datetime import datetime, timezone
from sqlalchemy import text
from fastapi import HTTPException
from .db import engine, psycopg_url
from .domain import search_text
from .industry_catalogue import industry_options, SOURCE_URL, CLASSIFICATION
from .wages import latest_for_companies
from .discovery_signals import growth_predicates
from . import wage_index

TAX = 'pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata'

def rebuild(conn):
    # Called under the snapshot importer lock, or by the standalone backfill below.
    conn.execute('DROP TABLE IF EXISTS discovery_companies_next, discovery_financials_next, discovery_state_next')
    conn.execute('''CREATE TABLE discovery_companies_next AS
      WITH tax AS (SELECT DISTINCT ON (company_number) company_number, data
        FROM source_records WHERE table_name=%s
        ORDER BY company_number, (data->>'Taksacijas_gads') DESC, source_id DESC)
      SELECT c.registration_number, coalesce(nullif(c.data->>'name_in_quotes',''), c.name) AS name,
        c.search_name,c.status,c.address, c.registered_on,
        nullif(trim(tax.data->>'Pamatdarbibas_NACE_kods'),'') AS industry,
        tax.data->>'Taksacijas_gads' AS industry_year,
        nullif(trim(tax.data->>'Juridiska_adrese_ATVK_nosaukums'),'') AS municipality,
        ''::text AS search_address
      FROM companies c LEFT JOIN tax ON tax.company_number=c.registration_number''', (TAX,))
    # Normalize once while building; runtime filter queries use indexed columns.
    conn.execute('CREATE TEMP TABLE discovery_addresses(reg text PRIMARY KEY, normalized text) ON COMMIT DROP')
    rows=conn.execute('SELECT registration_number,address,municipality FROM discovery_companies_next').fetchall()
    with conn.cursor().copy('COPY discovery_addresses FROM STDIN') as copy:
        for reg,address,municipality in rows: copy.write_row((reg,search_text(' '.join(filter(None,(address,municipality))))))
    del rows
    conn.execute('UPDATE discovery_companies_next d SET search_address=a.normalized FROM discovery_addresses a WHERE a.reg=d.registration_number')
    def numeric(expr):
        value=f"replace(replace(replace({expr},' ',''),chr(160),''),',','.')"
        return f"CASE WHEN {value} ~ '^[+-]?[0-9]+([.][0-9]+)?$' THEN ({value})::numeric END"
    # Select the last filing for each exact calendar year, preserving zeros and unknowns.
    conn.execute(f'''CREATE TABLE discovery_financials_next AS
      WITH filings AS (SELECT DISTINCT ON (company_number,year) company_number,year,source_id,metadata,income
        FROM financial_reports
        WHERE coalesce(nullif(metadata->>'source_type',''), CASE
          WHEN metadata->>'source_schema' LIKE '%%UKGP%%' THEN 'UKGP'
          WHEN metadata->>'source_schema' LIKE '%%BNAGP%%' THEN 'BNAGP'
          WHEN metadata->>'source_schema' LIKE '%%UGP%%' THEN 'UGP' END) IN ('UGP','individual')
          AND metadata->>'currency'='EUR'
          AND metadata->>'year_started_on'=year::text||'-01-01'
          AND metadata->>'year_ended_on'=year::text||'-12-31'
        ORDER BY company_number,year,coalesce(metadata->>'created_at','') DESC,
          CASE WHEN source_id ~ '^[0-9]+$' THEN source_id::numeric END DESC NULLS LAST,source_id DESC)
      SELECT company_number,year,source_id,
        ({numeric("income->>'net_turnover'")}) * CASE metadata->>'rounded_to_nearest' WHEN 'ONES' THEN 1 WHEN 'THOUSANDS' THEN 1000 END AS turnover,
        {numeric("metadata->>'employees'")} AS employees
      FROM filings''')
    conn.execute('CREATE UNIQUE INDEX ON discovery_companies_next(registration_number)')
    conn.execute('CREATE INDEX ON discovery_companies_next(industry)')
    conn.execute('CREATE INDEX ON discovery_companies_next(status)')
    conn.execute('CREATE INDEX ON discovery_companies_next USING gin(search_address gin_trgm_ops)')
    conn.execute('CREATE INDEX ON discovery_companies_next USING gin(search_name gin_trgm_ops)')
    conn.execute('CREATE UNIQUE INDEX ON discovery_financials_next(company_number,year)')
    conn.execute('CREATE INDEX ON discovery_financials_next(year,turnover DESC NULLS LAST)')
    conn.execute('CREATE INDEX ON discovery_financials_next(year,employees DESC NULLS LAST)')
    conn.execute('CREATE TABLE discovery_state_next AS SELECT observed_at,imported_at FROM snapshots WHERE id=1')
    for name in ('discovery_companies','discovery_financials','discovery_state'):
        conn.execute(f'DROP TABLE IF EXISTS {name}')
        conn.execute(f'ALTER TABLE {name}_next RENAME TO {name}')
        conn.execute(f'ANALYZE {name}')
    wage_index.rebuild(conn)

def ready(conn):
    if not conn.execute(text("SELECT to_regclass('discovery_state')")).scalar():
        raise HTTPException(503,'Uzņēmumu atlase īslaicīgi nav pieejama.')
    state=conn.execute(text('SELECT d.observed_at FROM discovery_state d JOIN snapshots s ON d.imported_at=s.imported_at')).scalar()
    if not state: raise HTTPException(503,'Uzņēmumu atlase tiek atjaunota. Mēģini vēlreiz.')
    return state

def options():
    with engine().connect() as c:
        at=ready(c)
        years=c.execute(text('SELECT year,count(*) AS count FROM discovery_financials GROUP BY year ORDER BY year DESC')).mappings().all()
        industries=c.execute(text("SELECT industry,count(*) AS count FROM discovery_companies WHERE industry IS NOT NULL AND status='active' GROUP BY industry ORDER BY industry")).mappings().all()
        places=c.execute(text("SELECT municipality,count(*) AS count FROM discovery_companies WHERE municipality IS NOT NULL AND status='active' GROUP BY municipality ORDER BY count(*) DESC LIMIT 100")).mappings().all()
        # Prefer the newest completed year with meaningful filing coverage; no record-specific dates.
        eligible=[r for r in years if r['year'] < datetime.now(timezone.utc).year]
        peak=max([r['count'] for r in eligible],default=0)
        default=next((r['year'] for r in eligible if r['count']>=peak*.5),None)
        return {'years':[r['year'] for r in years], 'default_year':default,'industries':industry_options(industries), 'industry_classification':CLASSIFICATION, 'industry_source_url':SOURCE_URL,
                'places':[dict(r) for r in places], 'snapshot_at':at.isoformat()}

def literal(value):
    return search_text(value).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')

def discover(q='', location='', industry='', year=None, turnover_min=None,turnover_max=None,
             employees_min=None,employees_max=None,status='active',sort='turnover',limit=25,offset=0,
             profitable_3y=False,turnover_growing=False,employees_growing=False,margin_falling=False):
    if (turnover_min is not None and turnover_max is not None and turnover_min>turnover_max) or (employees_min is not None and employees_max is not None and employees_min>employees_max):
        raise HTTPException(422,'Diapazona sākums pārsniedz beigas.')
    if year is None:
        year=options()['default_year']
    params={'year':year,'limit':limit,'offset':offset}
    conditions=[]
    if status!='all': conditions.append('c.status=:status');params['status']=status
    if q.strip():
        conditions.append("(c.search_name LIKE :q ESCAPE '\\' OR c.registration_number=:reg)")
        params.update(q='%'+literal(q.strip())+'%',reg=q.strip())
    if location.strip(): conditions.append("c.search_address LIKE :location ESCAPE '\\'");params['location']='%'+literal(location.strip())+'%'
    if industry:
        conditions.append("replace(c.industry,'.','') LIKE :industry")
        params['industry']=industry.replace('.','')+'%'
    for key,value,op in [('turnover_min',turnover_min,'>='),('turnover_max',turnover_max,'<='),('employees_min',employees_min,'>='),('employees_max',employees_max,'<=')]:
        if value is not None: conditions.append(f"f.{key.split('_')[0]} {op} :{key}");params[key]=value
    growth_joins,growth_conditions=growth_predicates(profitable_3y,turnover_growing,employees_growing,margin_falling)
    conditions.extend(growth_conditions)
    where=' AND '.join(f'({condition})' for condition in conditions) or 'TRUE'
    ordering={'turnover':'f.turnover DESC NULLS LAST','employees':'f.employees DESC NULLS LAST','wage':'w.monthly_gross DESC NULLS LAST','name':'c.name ASC'}.get(sort,'f.turnover DESC NULLS LAST')
    join='FROM discovery_companies c LEFT JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year'+growth_joins
    with engine().connect() as c:
        at=ready(c)
        total=c.execute(text(f'SELECT count(*) {join} WHERE {where}'),params).scalar_one()
        if sort == 'wage':
            wage_index.ready(c)
            join += ' LEFT JOIN discovery_wages w ON w.company_number=c.registration_number'
        rows=c.execute(text(f'SELECT c.*,f.turnover,f.employees,f.source_id AS report_id {join} WHERE {where} ORDER BY {ordering},c.registration_number LIMIT :limit OFFSET :offset'),params).mappings()
        items=[{k:v for k,v in dict(r).items() if k not in ('search_name','search_address')} for r in rows]
        wages=latest_for_companies(c,[item['registration_number'] for item in items],at.isoformat())
        from .company_web_publication import lookup as web_lookup
        for item in items:
            item["web_presence"]=web_lookup(item["registration_number"])
            item['wage_estimate']=wages[item['registration_number']]
        return {'items':items,'total':total,'year':year,'limit':limit,'offset':offset,'snapshot_at':at.isoformat(),
                'growth_filters':{'profitable_3y':profitable_3y,'turnover_growing':turnover_growing,
                                  'employees_growing':employees_growing,'margin_falling':margin_falling},
                'growth_basis':{'report_type':'individual','currency':'EUR','period':'calendar_year',
                                'year':year,'previous_year':year-1 if year else None,
                                'profit_years':list(range(year-2,year+1)) if year else [],'profit_measure':'profit_after_tax'}}

if __name__=='__main__':
    import psycopg
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(621913)')
        rebuild(conn)
    print('Discovery index published.')
