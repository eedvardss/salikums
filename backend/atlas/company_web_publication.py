"""Explicit publication of accepted crawler records; never reads live jobs in requests."""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from .publication import require_publication
from .company_web_enrichment import save_json

ROOT = Path(__file__).resolve().parents[2]/'.runtime/company-web/published'
router = APIRouter()


def safe_url(value):
    if not isinstance(value,str): return False
    try:
        u=urlsplit(value)
        return u.scheme in ('http','https') and bool(u.hostname) and not u.username and not u.password and u.port in (None,80,443)
    except ValueError: return False


def publish(sources, destination=ROOT):
    from PIL import Image
    from .company_web_pipeline import owner_evidence_allowed
    destination.mkdir(parents=True,exist_ok=True)
    rows={}
    strengths={}
    for source in sources:
        for path in sorted((source/'companies').glob('*.json')):
            r=json.loads(path.read_text())
            reg=r.get('registration_number','')
            if not re.fullmatch(r'\d{11}',reg) or r.get('decision')!='accepted' or r.get('status')!='verified' or r.get('automatic_rules_version')!=1: continue
            for w in r.get('websites',[])[:1]:
                e=w.get('evidence',{})
                if not safe_url(w.get('url')) or not safe_url(e.get('source_url')) or e.get('registration_number')!=reg or e.get('rule')!='named_legal_owner_before_exact_identifier': continue
                if not owner_evidence_allowed(e): continue
                strength = 0 if e.get('corroboration') == 'registry_address' else 1
                record={'website':w['url'],'source_url':e['source_url'],'checked_at':r.get('checked_at'),'icon_url':None,'phones':[]}
                for phone in r.get('phones',[]):
                    n=phone.get('number','')
                    if re.fullmatch(r'\+371[2689]\d{7}',n) and safe_url(phone.get('source_url')):
                        record['phones'].append({'number':n,'source_url':phone['source_url']})
                icon=w.get('favicon') or {}
                relative=icon.get('path','')
                if re.fullmatch(r'icons/[a-f0-9]{64}\.png',relative):
                    file=source/relative
                    if file.is_file() and file.stat().st_size<=1_000_000:
                        data=file.read_bytes(); digest=hashlib.sha256(data).hexdigest()
                        if digest==icon.get('sha256'):
                            try:
                                with Image.open(file) as image:
                                    valid=image.format=='PNG' and image.width<=128 and image.height<=128
                                    image.verify()
                            except (OSError, ValueError, SyntaxError):
                                valid=False
                            if valid:
                                icons=destination/'icons';icons.mkdir(exist_ok=True)
                                (icons/(digest+'.png')).write_bytes(data)
                                record['icon_url']='/api/v1/company-web/icons/'+digest+'.png'
                previous=rows.get(reg)
                if not previous or (strength, record['checked_at'] or '') > (strengths[reg], previous['checked_at'] or ''):
                    rows[reg]=record
                    strengths[reg]=strength
    save_json(destination/'companies.json',rows)
    return {'companies':len(rows),'icons':sum(bool(r['icon_url']) for r in rows.values()),'with_phone':sum(bool(r['phones']) for r in rows.values())}


@lru_cache(maxsize=2)
def _read(path, modified):
    return json.loads(Path(path).read_text())


def lookup(registration_number):
    file=ROOT/'companies.json'
    try: return _read(str(file),file.stat().st_mtime_ns).get(registration_number)
    except (OSError,ValueError): return None


@router.get('/api/v1/company-web/icons/{filename}')
def company_icon(filename:str):
    require_publication()
    if not re.fullmatch(r'[a-f0-9]{64}\.png',filename): raise HTTPException(404)
    path=ROOT/'icons'/filename
    if not path.is_file(): raise HTTPException(404)
    return FileResponse(path,media_type='image/png',headers={'Cache-Control':'public, max-age=31536000, immutable','X-Content-Type-Options':'nosniff'})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sources',nargs='+',type=Path)
    args=p.parse_args()
    print(json.dumps(publish(args.sources)))
