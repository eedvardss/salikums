"""Building, premises, ownership-type, mark and value-composition facts for one cadastral object.

Reads the remaining VZD cadastre open-data resources (Property, Ownership, PremiseGroup, Mark)
through the bounded municipal-packet index in map_cadastral_profile. Ownership is limited to
the public legal status and person type the source publishes; no names or codes exist there.
"""

import json
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response

from . import map_cadastral_profile as cadastre
from .map_property_tax import LAW_URL, estimate

router = APIRouter(prefix='/api/v1/map/cadastre/details', tags=['map'])
FLAT_PROPERTIES = ('Dzīvokļa īpašums', 'Paātrināti privatizēts dzīvoklis')
BUILDING_FIELDS = (
    'kindName',
    'wearGroup',
    'wearPercent',
    'wearDate',
    'elements',
    'volumeM3',
    'areas',
    'premiseGroupCount',
    'improvements',
    'unauthorised',
    'notForLandBook',
)
RIGA_RULES = 'https://www.riga.lv/lv/nekustama-ipasuma-nodoklis'


def municipality(region):
    from .map_vector_cadastre import connect

    with connect() as db:
        for (value,) in db.execute('SELECT value FROM regions'):
            row = json.loads(value)
            if row.get('code') == region:
                return re.sub(r'^\d+\.\s*', '', row.get('name', ''))
    return ''


def mark_label(code, name):
    # Mark types 1001–1299 / 2001–2099 name a public lake / river (Civillikuma 1. pielikums).
    if re.fullmatch(r'1[0-2]\d\d', code):
        return f'Publiskais ezers · {name}'
    if re.fullmatch(r'20\d\d', code):
        return f'Publiskā upe · {name}'
    return name


def _ownership(properties, owners, building_owners):
    groups = {}
    whole = []
    for ref, prop in sorted(properties.items()):
        pairs = owners.get(ref, {}).get('owners', [])
        if prop['kind'] in FLAT_PROPERTIES:
            group = groups.setdefault(
                prop['kind'], {'kind': prop['kind'], 'count': 0, 'persons': {}, 'mixed': 0, 'unknown': 0}
            )
            group['count'] += 1
            persons = {person for _, person in pairs}
            for person in persons:
                group['persons'][person] = group['persons'].get(person, 0) + 1
            group['mixed'] += len(persons) > 1
            group['unknown'] += not persons
        else:
            whole.append(
                {'reference': ref, 'kind': prop['kind'], 'division': prop.get('division', ''), 'owners': pairs}
            )
    return {
        'properties': whole[:10],
        'flats': list(groups.values()),
        'building': building_owners,
    }


def details(kind, reference):
    region = cadastre.region_of(kind, reference)
    result = {
        'kind': kind,
        'reference': reference,
        'municipality': municipality(region),
        'building': None,
        'premiseGroups': [],
        'premiseGroupsLimited': False,
        'ownership': None,
        'marks': [],
        'composition': None,
        'tax': None,
        'sources': [],
        'unavailable': [],
    }
    prepared = {}

    def attempt(resource, call):
        try:
            value, source = call()
            prepared[resource] = source.get('preparedAt', '')
            return value
        except Exception:  # noqa: BLE001 - any source failure is reported as unavailable
            if resource not in result['unavailable']:
                result['unavailable'].append(resource)
            return None

    if kind == 'building':
        facts = attempt('building', lambda: cadastre._load('building', region, 'building', reference)) or {}
        detail = {key: facts[key] for key in BUILDING_FIELDS if key in facts}
        result['building'] = detail or None
        groups = attempt(
            'premisegroup', lambda: cadastre._children('premisegroup', region, 'premisegroup', reference, 1001)
        )
        if groups:
            result['premiseGroups'] = [facts for _, facts in groups[:1000]]
            result['premiseGroupsLimited'] = len(groups) > 1000

    links = attempt('property', lambda: cadastre._children('property', region, 'property', reference, 1001)) or []
    numbers = [number for number, _ in links[:1000]]
    properties = (
        attempt('property', lambda: cadastre._lookup('property', region, 'property', numbers)) if numbers else {}
    ) or {}
    owners = (
        attempt('ownership', lambda: cadastre._lookup('ownership', region, 'property', numbers)) if numbers else {}
    )
    building_owners = []
    if kind == 'building':
        direct = attempt('ownership', lambda: cadastre._lookup('ownership', region, 'building', [reference]))
        building_owners = (direct or {}).get(reference, {}).get('owners', [])
    if owners is not None and not {'property', 'ownership'} & set(result['unavailable']):
        result['ownership'] = _ownership(properties, owners, building_owners)

    whole = [p for p in properties.values() if p['kind'] not in FLAT_PROPERTIES]
    marks = attempt('mark', lambda: cadastre._lookup('mark', region, kind, [reference]))
    if marks is not None:
        found = [(kind, m) for m in marks.get(reference, {}).get('marks', [])]
        if whole:
            extra = attempt('mark', lambda: cadastre._lookup('mark', region, 'property', [p['reference'] for p in whole]))
            found += [('property', m) for facts in (extra or {}).values() for m in facts.get('marks', [])]
        result['marks'] = [
            {'scope': scope, 'label': mark_label(m['code'], m['name']), 'date': m['date']} for scope, m in found[:50]
        ]

    # Value composition: the undivided property holding this object, else the object itself.
    holder = whole[0] if len(whole) == 1 else None
    objects = (
        sorted(
            (o for o in holder['objects'] if o['type'] in ('parcel', 'building')),
            key=lambda o: (o['type'] != 'parcel', o['reference']),
        )[:50]
        if holder
        else [{'type': kind, 'reference': reference}]
    )
    values = {}
    for typ in ('parcel', 'building'):
        refs = [o['reference'] for o in objects if o['type'] == typ]
        if refs:
            found = attempt('valuation', lambda typ=typ, refs=refs: cadastre._lookup('valuation', region, typ, refs))
            if found is None:
                objects = []
                break
            values.update(found)
    if objects:
        building_refs = [o['reference'] for o in objects if o['type'] == 'building']
        buildings = (
            attempt('building', lambda: cadastre._lookup('building', region, 'building', building_refs))
            if building_refs
            else {}
        ) or {}
        rows = []
        for o in objects:
            fiscal = [v for v in values.get(o['reference'], {}).get('values', []) if v['kind'] == 'fisc']
            facts = buildings.get(o['reference'], {})
            rows.append(
                {
                    'type': o['type'],
                    'reference': o['reference'],
                    'use': facts.get('use', ''),
                    'useCode': facts.get('useCode', ''),
                    'flatArea': facts.get('areas', {}).get('flats'),
                    'value': fiscal[0]['amount'] if len(fiscal) == 1 else None,
                    'date': fiscal[0]['date'] if len(fiscal) == 1 else '',
                }
            )
        complete = all(r['value'] is not None for r in rows)
        result['composition'] = {
            'property': holder['reference'] if holder else '',
            'propertyKind': holder['kind'] if holder else '',
            'divided': holder.get('division', '') if holder else '',
            'objects': [{k: v for k, v in r.items() if k not in ('useCode', 'flatArea')} for r in rows],
            'total': round(sum(r['value'] for r in rows), 2) if complete else None,
        }
        if not holder:
            tax = {'reason': 'no-property'}
        elif holder.get('division'):
            tax = {'reason': 'divided'}
        else:
            tax = estimate(rows)
            persons = sorted({p for _, p in (owners or {}).get(holder['reference'], {}).get('owners', [])})
            tax['owners'] = persons
        tax['law'] = LAW_URL
        tax['rules'] = RIGA_RULES if region == '0001000' else ''
        result['tax'] = tax
    result['sources'] = [{'resource': k, 'preparedAt': v} for k, v in sorted(prepared.items()) if v]
    return result


@router.get('/{kind}/{reference}')
def get_details(kind: Literal['parcel', 'building'], reference: str, response: Response):
    if not re.fullmatch(r'\d{11}' if kind == 'parcel' else r'\d{14}', reference):
        raise HTTPException(400, 'Nederīgs kadastra apzīmējums.')
    result = details(kind, reference)
    response.headers['Cache-Control'] = 'no-store' if result['unavailable'] else 'public, max-age=900'
    return result
