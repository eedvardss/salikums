"""Property-tax (NĪN) estimate at the state default rates, from fiscal cadastral values.

Likums "Par nekustamā īpašuma nodokli", https://likumi.lv/ta/id/43913, text checked 9 Oct 2026:
- 3. panta 1. daļa: municipalities set 0.2–3 % in binding rules; without published rules:
  1) 1.5 % for land, buildings (except point 2) and engineering structures;
  2) housing not used for business: 0.2 % up to €56,915, 0.4 % on the part €56,915–106,715,
     0.6 % on the part above €106,715.
- 3. panta 1.² daļa: the point 2 rates also apply to auxiliary buildings of residential houses.
- 3. panta 1.⁷–1.⁸ daļa: housing owned or legally possessed by a merchant is taxed at 1.5 %,
  unless it is let for living and the lease is registered in the Land Register.
- 3. panta 3. daļa: the base is the object's cadastral value on 1 January of the tax year
  (the fiscal value; the universal value is not a tax base).
Not modelled: the 3. panta 3.¹ daļa minimum of €7 (it applies per taxpayer per municipality,
across all of a taxpayer's objects, so one property cannot show it; the page states it as a note),
municipal rates and reliefs, undeclared-residence rates, the 1.5 % surcharge for
uncultivated farmland (1.¹), 3 % for dilapidated buildings (1.⁴), rural-land special value
(12.–16.), the sanctions rate (3.² pants) and state/municipal exemptions (1. panta 2. daļa).
Ambiguities are reported as a range or omitted, never guessed.
"""

LAW_URL = 'https://likumi.lv/ta/id/43913-par-nekustama-ipasuma-nodokli'
BASE_RATE = 0.015
HOUSING_BANDS = ((56_915, 0.002), (106_715, 0.004), (float('inf'), 0.006))
LOWEST_HOUSING_RATE = HOUSING_BANDS[0][1]


def housing(value):
    """Progressive housing tax for one cadastral value (3. panta 1. daļas 2. punkts)."""
    tax, lower = 0.0, 0
    for upper, rate in HOUSING_BANDS:
        if value > lower:
            tax += (min(value, upper) - lower) * rate
        lower = upper
    return tax


def residential(use_code):
    # Būvju klasifikācija group 11 is residential buildings (1110, 1121, 1122, 1130).
    return isinstance(use_code, str) and use_code.startswith('11')


def estimate(objects):
    """Annual estimate for one undivided property.

    objects: [{'type': 'parcel'|'building', 'value': fiscal €, 'useCode': str, 'flatArea': m²}].
    Returns {'natural': {'min', 'max'} | None, 'merchant': float, 'reason': str} or {'reason'}.
    A building without a known use code is never assumed non-residential.
    """
    if not objects or any(not isinstance(o.get('value'), (int, float)) for o in objects):
        return {'reason': 'missing-value'}
    if any(o['type'] == 'building' and not o.get('useCode') for o in objects):
        return {'reason': 'missing-use'}
    land = sum(o['value'] for o in objects if o['type'] == 'parcel')
    buildings = [o for o in objects if o['type'] == 'building']
    houses = [o['value'] for o in buildings if residential(o.get('useCode'))]
    others = [o for o in buildings if not residential(o.get('useCode'))]
    base = land * BASE_RATE
    # 1.⁷–1.⁸: a merchant's housing is 1.5 % unless let with a registered lease.
    merchant = base + sum(o['value'] for o in buildings) * BASE_RATE
    result = {'merchant': round(merchant, 2), 'natural': None, 'reason': ''}
    if not houses:
        if any(o.get('flatArea') for o in others):
            # Flats inside a non-residential building may take housing rates; share unknown.
            result['reason'] = 'flats-in-non-residential'
        else:
            result['natural'] = {'min': round(merchant, 2), 'max': round(merchant, 2)}
        return result
    if any(o.get('flatArea') for o in others):
        result['reason'] = 'flats-in-non-residential'
        return result
    extra = sum(o['value'] for o in others)
    # Bounds hold whether the bands apply per house or to all houses together (housing is
    # superadditive), and whether other buildings are auxiliary (1.²) or taxed at 1.5 %.
    low = base + sum(housing(v) for v in houses) + extra * LOWEST_HOUSING_RATE
    high = base + housing(sum(houses)) + extra * BASE_RATE
    result['natural'] = {'min': round(low, 2), 'max': round(high, 2)}
    return result
