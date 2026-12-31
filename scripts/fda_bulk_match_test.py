import unittest
from fda_bulk_match import build, build_events, valid_date

class BulkMatchTest(unittest.TestCase):
    def drug(self, key, generic, **kw):
        return dict(key=key, generic=generic, name=generic, source_ids=['CHEMBL1'], **kw)
    def app(self, n, kind='NDA'):
        return dict(ApplNo=n, ApplType=kind)
    def product(self, n, ingredient, brand='BRAND'):
        return dict(ApplNo=n, ProductNo='001', ActiveIngredient=ingredient, DrugName=brand)
    def sub(self, n, day, kind='ORIG', status='AP'):
        return dict(ApplNo=n, SubmissionType=kind, SubmissionStatus=status, SubmissionStatusDate=day, SubmissionNo='1')
    def test_earliest_and_ineligible_submissions(self):
        rows=build([self.drug('x','foo')], [self.app('1'),self.app('2'),self.app('3')],
                   [self.product('1','FOO'),self.product('2','FOO'),self.product('3','FOO')],
                   [self.sub('1','2014-01-01'),self.sub('2','2020-01-01'),self.sub('3','2010-01-01','SUPPL')])
        self.assertEqual([(x['approval_date'],x['status']) for x in rows],[('2014-01-01','earliest_outside_window')])
    def test_ambiguous_combination_and_suffix_do_not_match(self):
        ds=[self.drug('a','foo'),self.drug('b','foo'),self.drug('c','bar'),self.drug('d','bar and baz')]
        self.assertEqual(build(ds,[self.app('1'),self.app('2'),self.app('3')],
            [self.product('1','foo'),self.product('2','bar salt'),self.product('3','bar and baz')],
            [self.sub(str(i),'2020-01-01') for i in range(1,4)]),[])
    def test_related_older_salt_is_warning(self):
        rows=build([self.drug('x','foo')],[self.app('1'),self.app('2')],
            [self.product('1','foo'),self.product('2','foo salt')],
            [self.sub('1','2020-01-01'),self.sub('2','2012-01-01')])
        self.assertEqual(rows[0]['status'],'earlier_related_record_review')
        self.assertIn('2012-01-01',rows[0]['earlier_related_fda_records_for_review'])
    def test_event_gate_and_existing_date(self):
        d=self.drug('x','foo',first_fda_year=2019)
        event=dict(active_ingredient='FOO',approval_date='2026-01-01',review_status='verified',include_in_annual='yes',event_id='e',center='CDER',product_name='foo',application_number='',source_url='https://www.fda.gov/',retrieval_date='2026-12-29')
        self.assertEqual(build_events([d],[event],[])[0]['status'],'existing_earlier_date_review')
        self.assertEqual(build_events([d],[dict(event,review_status='pending')],[]),[])
    def test_dates(self):
        self.assertEqual(valid_date('2020-02-30'),'')
        self.assertEqual(valid_date('2020-02-29 00:00:00'),'2020-02-29')

if __name__ == '__main__': unittest.main()
