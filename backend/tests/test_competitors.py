"""Unit checks plus ATLAS_INTEGRATION=1 checks against the read-only local snapshot."""
import importlib.util
import os
import unittest
from pathlib import Path

from atlas import competitors as module

class SortingTest(unittest.TestCase):
    def test_nulls_last_zero_losses_and_stable_ties(self):
        rows = [dict(registration_number=k, turnover=v) for k,v in [('e',None),('d',0),('c',-10),('b',100),('a',100)]]
        for direction, expected in [('desc',['a','b','d','c','e']),('asc',['c','d','a','b','e'])]:
            self.assertEqual([r['registration_number'] for r in module.select_peers(rows,100,'turnover',direction,False)],expected)

    def test_size_filter_is_inclusive_and_optional(self):
        rows = [dict(registration_number=str(i),turnover=v) for i,v in enumerate([None,0,49,50,100,200,201])]
        self.assertEqual([r['turnover'] for r in module.select_peers(rows,100,'turnover','desc',True)],[200,100,50])
        self.assertEqual(len(module.select_peers(rows,None,'turnover','desc',False)),7)
        self.assertEqual(module.select_peers(rows,0,'turnover','desc',True),[])

    def test_margin_unknown_for_zero_or_missing_turnover(self):
        for turnover, expected in [('0',None),(None,None),('100',-20)]:
            row=dict(registration_number='1',name='Example',industry='6110',industry_year='2024',
                metadata=dict(id='1',year=2025,rounded_to_nearest='THOUSANDS'),
                income=dict(net_turnover=turnover,income_after_income_taxes='-20'))
            self.assertEqual(module.present(row)['margin'],expected)
            self.assertEqual(module.present(row)['profit_after_tax'],-20000)

@unittest.skipUnless(os.getenv('ATLAS_INTEGRATION') == '1', 'requires local snapshot')
class IndustryTest(unittest.TestCase):
    def population(self, reg, year, industry):
        with module.engine().connect() as conn:
            conn.execute(module.text('SET TRANSACTION READ ONLY'))
            raw=conn.execute(module.text('''SELECT c.registration_number,c.name,c.industry,c.industry_year,r.metadata,r.income
                FROM discovery_companies c JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
                JOIN financial_reports r ON r.company_number=f.company_number AND r.source_id=f.source_id
                WHERE c.status='active' AND c.registration_number<>:reg AND replace(c.industry,'.','')=:industry'''),
                dict(reg=reg,year=year,industry=industry)).mappings().all()
            for row in raw:
                view=module.financial_view(row)
                self.assertEqual(view['period_start'],f'{year}-01-01')
                self.assertEqual(view['period_end'],f'{year}-12-31')
                self.assertIn(view['type'],['UGP','individual'])
                self.assertEqual(view['currency'],'EUR')
            return [module.present(r) for r in raw]

    def test_global_column_sorting_pagination_and_exact_scope(self):
        for reg,year in [('40003900010',2025),('40103900008',2024)]:
            initial=module.load(reg,year)
            population=self.population(reg,year,initial['industry'])
            self.assertGreater(len(population),10)
            for sort in module.SORTS:
                for direction in ('asc','desc'):
                    result=module.load(reg,year,sort=sort,direction=direction)
                    known=[r for r in population if r[sort] is not None]
                    known.sort(key=lambda r:r['registration_number'])
                    known.sort(key=lambda r:r[sort],reverse=direction=='desc')
                    unknown=sorted([r for r in population if r[sort] is None],key=lambda r:r['registration_number'])
                    expected=known+unknown
                    self.assertEqual(result['items'],expected[:10])
                    self.assertEqual(result['total'],len(population))
                    self.assertEqual(result['company']['registration_number'],reg)
                    second=module.load(reg,year,sort=sort,direction=direction,offset=10)
                    self.assertEqual(second['items'],expected[10:20])
                    self.assertTrue(result['has_more'])
            last=module.load(reg,year,offset=len(population)-1)
            self.assertEqual(len(last['items']),1)
            self.assertFalse(last['has_more'])

    def test_broader_scope_size_filter_and_missing_year(self):
        reg='40003900010'
        exact=module.load(reg,2025)
        broad=module.load(reg,2025,'division')
        self.assertGreater(broad['total'],exact['total'])
        self.assertTrue(all(r['industry'].startswith('61') for r in broad['items']))
        similar=module.load(reg,2025,similar=True)
        population=self.population(reg,2025,exact['industry'])
        revenue=exact['company']['turnover']
        self.assertEqual(similar['total'],sum(r['turnover'] is not None and revenue/2<=r['turnover']<=revenue*2 for r in population))
        missing=module.load(reg,1900)
        self.assertIsNone(missing['company']['turnover'])
        self.assertEqual(missing['items'],[])
        self.assertEqual(missing['total'],0)

if __name__ == '__main__':
    unittest.main()
