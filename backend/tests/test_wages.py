"""Wage estimates remain explicit, period-consistent and privacy bounded."""
import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import event, text

from atlas import wages
from atlas.models import WageHistory

SNAPSHOT = '2026-09-20T00:00:00+00:00'
SOURCES = [
    {'name': wages.ANNUAL_TAX, 'url': wages.SOURCE_URLS[wages.ANNUAL_TAX], 'observed_at': '2026-09-19T00:00:00Z'},
    {'name': wages.QUARTERLY_TAX, 'url': wages.SOURCE_URLS[wages.QUARTERLY_TAX], 'observed_at': '2026-09-20T00:00:00Z'},
]


def annual(year=2024, employees=10, contributions='40.908'):
    return {'Taksacijas_gads': year, 'Videjais_nodarbinato_personu_skaits_cilv': employees,
            'Taja_skaita_VSAOI': contributions}


def quarter(year=2026, q=2, employees=10, contributions='10.227'):
    return {'Taksacijas_gads_ceturksnis': f'{year}. gada {q}. ceturksnis',
            'Videjais_nodarbinato_personu_skaits_cilv': employees,
            'Taja_skaita_VSAOI_summa': contributions}


def history(annual_rows=(), quarter_rows=()):
    return wages.wage_history(annual_rows, quarter_rows, SNAPSHOT, SOURCES)


def test_same_period_formula_units_and_provenance():
    data=history([annual()], [quarter()])
    annual_point=next(p for p in data['history'] if p['period_kind']=='annual')
    quarterly_point=data['latest']
    assert annual_point['estimated_monthly_gross_eur']==1000
    assert annual_point['social_insurance_paid_eur']==40908
    assert annual_point['months']==12
    assert quarterly_point['estimated_monthly_gross_eur']==1000
    assert quarterly_point['social_insurance_paid_eur']==10227
    assert quarterly_point['months']==3
    assert quarterly_point['period_start']=='2026-04-01'
    assert quarterly_point['period_end']=='2026-06-30'
    assert quarterly_point['standard_contribution_rate']==0.3409
    assert quarterly_point['method']=='vid_vsaoi_standard_rate'
    assert quarterly_point['source_url']==SOURCES[1]['url']
    assert quarterly_point['source_observed_at']==SOURCES[1]['observed_at']
    assert quarterly_point['snapshot_at']==SNAPSHOT
    WageHistory.model_validate(data)


def test_unicode_grouping_whitespace_and_decimal_comma():
    point=history(quarter_rows=[quarter(employees='1\u00a0253',contributions='3\u202f518,87')])['latest']
    assert point['employees']==1253
    assert point['social_insurance_paid_eur']==3518870
    assert point['estimated_monthly_gross_eur']==2746.02
    assert wages.numeric(' \t1 234\n')==1234
    assert history(quarter_rows=[quarter(employees='3,5')])['latest']['status']=='estimated'


@pytest.mark.parametrize('employees,status', [(None,'invalid_employees'),('','invalid_employees'),
    ('NaN','invalid_employees'),('Infinity','invalid_employees'),(-1,'invalid_employees'),
    (0,'invalid_employees'),(1,'small_group'),(2.999,'small_group'),(3,'estimated')])
def test_employee_count_and_small_group_suppression(employees,status):
    point=history(quarter_rows=[quarter(employees=employees)])['latest']
    assert point['status']==status
    assert (point['estimated_monthly_gross_eur'] is not None)==(status=='estimated')


@pytest.mark.parametrize('threshold,employees,status', [(5,4,'small_group'),(5,5,'estimated'),(1,1,'estimated')])
def test_minimum_headcount_is_a_config_switch_with_default_three(monkeypatch,threshold,employees,status):
    monkeypatch.delenv('ATLAS_WAGE_MIN_EMPLOYEES',raising=False)
    assert history(quarter_rows=[quarter(employees=2)])['latest']['minimum_employees']==3
    monkeypatch.setenv('ATLAS_WAGE_MIN_EMPLOYEES',str(threshold))
    point=history(quarter_rows=[quarter(employees=employees)])['latest']
    assert (point['status'],point['minimum_employees'])==(status,threshold)


@pytest.mark.parametrize('contributions,status', [(None,'missing_contributions'),('','missing_contributions'),
    ('NaN','missing_contributions'),('Infinity','missing_contributions'),('-0.01','negative_contributions'),
    ('0','estimated')])
def test_contributions_unknown_negative_and_published_zero(contributions,status):
    point=history(quarter_rows=[quarter(contributions=contributions)])['latest']
    assert point['status']==status
    if contributions=='0':
        assert point['estimated_monthly_gross_eur']==0
    else:
        assert point['estimated_monthly_gross_eur'] is None


def test_unsupported_year_never_uses_todays_rate():
    for year in [2022,2027]:
        point=history([annual(year=year)])['latest']
        assert point['status']=='unsupported_year'
        assert point['estimated_monthly_gross_eur'] is None
        assert point['standard_contribution_rate'] is None
    assert history([annual(year=2023)])['latest']['standard_contribution_rate']==0.3409


def test_latest_published_unavailable_point_never_falls_back_to_old_estimate():
    data=history(quarter_rows=[quarter(q=1),quarter(q=2,employees=2)])
    assert data['latest']['period']=='2026-Q2'
    assert data['latest']['status']=='small_group'
    assert data['latest']['estimated_monthly_gross_eur'] is None
    assert data['latest']['change_from']=='2026-Q1'
    assert data['latest']['change_amount_eur'] is None
    assert data['history'][1]['estimated_monthly_gross_eur']==1000


def test_only_adjacent_same_kind_periods_get_deltas():
    data=history([annual(2023),annual(2024,contributions='49.0896')],
        [quarter(2025,4),quarter(2026,1,contributions='12.2724'),quarter(2026,2,contributions='13.49964')])
    points={p['period']:p for p in data['history']}
    assert points['2024']['change_from']=='2023'
    assert points['2024']['change_amount_eur']==200
    assert points['2024']['change_percent']==20
    assert points['2026-Q1']['change_from']=='2025-Q4'
    assert points['2026-Q1']['change_amount_eur']==200
    assert points['2026-Q1']['change_percent']==20
    assert points['2026-Q2']['change_amount_eur']==120
    assert points['2026-Q2']['change_percent']==10
    # A missing quarter is not bridged by the preceding annual period or Q4.
    gap=history([annual(2025)], [quarter(2025,4),quarter(2026,2)])['latest']
    assert gap['change_from'] is None
    assert gap['change_amount_eur'] is None
    assert gap['change_percent'] is None


def test_zero_baseline_preserves_amount_change_without_infinite_percentage():
    point=history(quarter_rows=[quarter(q=1,contributions='0'),quarter(q=2)])['latest']
    assert point['change_from']=='2026-Q1'
    assert point['change_amount_eur']==1000
    assert point['change_percent'] is None


def test_no_cross_kind_delta_and_quarter_wins_matching_period_end():
    data=history([annual(2025)], [quarter(2025,4)])
    assert data['latest']['period']=='2025-Q4'
    assert all(p['change_from'] is None for p in data['history'])
    assert history([annual(2025)], [quarter(2025,3)])['latest']['period']=='2025'


def test_duplicate_identical_inputs_do_not_duplicate_history_or_deltas():
    data=history(quarter_rows=[quarter(q=1),quarter(q=2),quarter(q=2,employees='10',contributions='10,227')])
    assert len(data['history'])==2
    assert data['latest']['status']=='estimated'
    assert data['latest']['change_amount_eur']==0


def test_conflicting_occurrences_are_unavailable_not_guessed_revisions():
    data=history(quarter_rows=[quarter(q=1),quarter(q=2),quarter(q=2,employees=11)])
    assert data['latest']['period']=='2026-Q2'
    assert data['latest']['status']=='conflicting_records'
    assert data['latest']['estimated_monthly_gross_eur'] is None
    assert data['latest']['employees'] is None
    assert data['latest']['social_insurance_paid_eur'] is None
    assert data['latest']['change_percent'] is None


def test_invalid_periods_are_counted_without_inventing_dates():
    data=history([annual(year='bad')], [quarter(q=5)])
    assert data['latest'] is None
    assert data['history']==[]
    assert data['invalid_period_records']==2
    assert wages.parse_period('2026-Q2','quarter')==(2026,2)
    assert wages.parse_period('2026. gada 0. ceturksnis','quarter') is None
    assert wages.parse_period('2026-01-01','annual') is None


def test_empty_input_and_empty_batch_need_no_database():
    assert history()=={'latest':None,'history':[],'invalid_period_records':0}
    assert wages.latest_for_companies(None,[],SNAPSHOT)=={}


@pytest.mark.skipif(os.getenv('ATLAS_INTEGRATION')!='1',reason='requires local snapshot')
def test_real_profile_and_discovery_share_latest_vid_wage_snapshot():
    from atlas import services, discovery
    from atlas.db import engine
    examples=[('40003900010',2746.02,2165.10),('40003900012',1151.24,1094.30),('40103900008',2009.01,1925.10)]
    for reg,current,previous in examples:
        profile=services.get_company(reg)
        points={p['period']:p for p in profile['wages']['history']}
        point=profile['wages']['latest']
        assert point['period']=='2026-Q2'
        assert point['estimated_monthly_gross_eur']==current
        assert points['2026-Q1']['estimated_monthly_gross_eur']==previous
        assert point['change_from']=='2026-Q1'
        assert point['change_amount_eur']==round(current-previous,2)
        # Selecting a UR financial year does not relabel newer VID wage data.
        result=discovery.discover(q=reg,year=2024,limit=10)
        assert result['year']==2024
        assert result['items'][0]['wage_estimate']==point
    with engine().connect() as conn:
        conn.execute(text('SET TRANSACTION READ ONLY'))
        at=datetime(2026,9,20,tzinfo=timezone.utc).isoformat()
        rows=conn.execute(text("SELECT registration_number FROM discovery_companies ORDER BY registration_number LIMIT 50")).scalars().all()
        statements=[]
        def collect(conn,cursor,statement,params,context,executemany):
            statements.append(statement)
        event.listen(conn,'before_cursor_execute',collect)
        try:
            batch=wages.latest_for_companies(conn,rows,at)
        finally:
            event.remove(conn,'before_cursor_execute',collect)
        assert len(statements)==1
        assert set(batch)==set(rows)
        assert any(value is None for value in batch.values())
