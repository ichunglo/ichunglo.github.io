#!/usr/bin/env python3
"""Tests for aggregation semantics, evidence gates and the isolated SQLite layer."""
import csv
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import fda_2026_build as f

class BuildTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.events=self.root/'events.csv'; self.coverage=self.root/'coverage.csv'
        self.base={'event_id':'ev-1','center':'CDER','scope_category':'novel_drug','product_name':'Example',
          'active_ingredient':'Example ingredient','application_number':'NDA 123456','approval_date':'2026-02-01',
          'indication':'Example indication','patient_population':'','source_url':'https://www.fda.gov/example',
          'retrieval_date':'2026-12-29','review_status':'verified','include_in_annual':'yes','exclusion_reason':'','notes':''}
        self.cover={'year':'2026','center':'CDER','coverage_status':'complete','as_of':'2026-12-29',
          'source_url':'https://www.fda.gov/annual','notes':'', 'reconciled_count':'1',
          'reconciliation_source_url':'https://www.fda.gov/annual','reconciliation_notes':'Count compared to the reviewed FDA annual list.'}
        self.write(self.events,f.EVENT_FIELDS,[self.base])
        self.write(self.coverage,f.COVERAGE_FIELDS+f.COVERAGE_RECONCILIATION_FIELDS,[self.cover])

    def write(self,path,fields,records):
        with path.open('w',encoding='utf8',newline='') as handle:
            w=csv.DictWriter(handle,fieldnames=fields); w.writeheader(); w.writerows(records)

    def build(self): return f.build(self.events,self.coverage,'2026-12-29')

    def test_cder_separate_cber_unknown_not_zero(self):
        row=self.build()[4]['years'][-1]
        self.assertEqual(row['cder_count'],1)
        self.assertIsNone(row['cber_count']); self.assertIsNone(row['total_count'])
        self.assertEqual(row['cber_coverage'],'not_reviewed')

    def test_multiple_sources_do_not_double_count(self):
        second=dict(self.base,source_url='https://www.fda.gov/second')
        self.write(self.events,f.EVENT_FIELDS,[self.base,second])
        result=self.build()
        self.assertEqual(result[4]['years'][-1]['cder_count'],1)
        out=self.root/'out'; f.write_output(out,result,[self.events,self.coverage])
        with closing(sqlite3.connect(out/'fda_2026_layer.sqlite')) as db:
            self.assertEqual(db.execute('select count(*) from fda_product_event').fetchone()[0],1)
            self.assertEqual(db.execute('select count(*) from fda_event_source').fetchone()[0],2)
        self.assertIsNone(json.loads((out/'fda_2026_annual.json').read_text())['years'][-1]['cber_count'])
        with self.assertRaises(FileExistsError): f.write_output(out,result,[self.events,self.coverage])

    def test_duplicate_application_is_rejected(self):
        other=dict(self.base,event_id='ev-2',product_name='Another name')
        self.write(self.events,f.EVENT_FIELDS,[self.base,other])
        with self.assertRaisesRegex(ValueError,'duplicate application'): self.build()

    def test_application_aliases_and_nonoriginal_supplements(self):
        for a,b in [('BLA 125825','125825/0'),('NDA 021-436','21436'),('STN: 125825/000','BLA 125825')]:
            with self.subTest(a=a,b=b):
                self.assertEqual(f.application_key(a,'example',True),f.application_key(b,'example',True))
        with self.assertRaisesRegex(ValueError,'supplement'):
            f.application_key('BLA 125825/1','example',True)
        with self.assertRaisesRegex(ValueError,'unsupported'):
            f.application_key('BLA 125825 or 125826','example',True)
        a=dict(self.base,application_number='BLA 125825')
        b=dict(self.base,event_id='ev-2',product_name='Other',application_number='125825/0')
        self.write(self.events,f.EVENT_FIELDS,[a,b])
        with self.assertRaisesRegex(ValueError,'duplicate application'): self.build()

    def test_counted_records_need_product_identity_and_indication(self):
        for field in ('active_ingredient','application_number','indication'):
            for value in ('','unknown'):
                with self.subTest(field=field,value=value):
                    self.write(self.events,f.EVENT_FIELDS,[dict(self.base,**{field:value})])
                    with self.assertRaisesRegex(ValueError,field): self.build()

    def test_verified_match_requires_baseline(self):
        path=self.root/'mapping.csv'
        self.write(path,f.MATCH_FIELDS,[{'event_id':'ev-1','drug_id':'D1','match_status':'verified',
             'identity_basis':'application and ingredient','source_url':'https://www.fda.gov/example','notes':''}])
        with self.assertRaisesRegex(ValueError,'requires --baseline'):
            f.build(self.events,self.coverage,'2026-12-29',path)

    def test_cannot_claim_complete_with_pending(self):
        self.write(self.events,f.EVENT_FIELDS,[dict(self.base,review_status='pending',include_in_annual='pending')])
        with self.assertRaisesRegex(ValueError,'pending eligibility'): self.build()

    def test_non_fda_source_and_unreviewed_counts_are_rejected(self):
        self.write(self.events,f.EVENT_FIELDS,[dict(self.base,source_url='https://example.org/drug')])
        with self.assertRaisesRegex(ValueError,'FDA source'): self.build()
        self.write(self.events,f.EVENT_FIELDS,[dict(self.base,review_status='pending')])
        with self.assertRaisesRegex(ValueError,'require verified'): self.build()

    def test_partial_coverage_is_unknown_and_complete_zero_is_zero(self):
        self.write(self.coverage,f.COVERAGE_FIELDS+f.COVERAGE_RECONCILIATION_FIELDS,[dict(self.cover,coverage_status='partial'),
           {'year':'2025','center':'CBER','coverage_status':'complete','as_of':'2026-12-29',
             'source_url':'https://www.fda.gov/year','notes':'Review found none',
             'reconciled_count':'0','reconciliation_source_url':'https://www.fda.gov/another-register',
             'reconciliation_notes':'Reviewed both official lists for eligible cell and gene therapy approvals.'}])
        rows=self.build()[4]['years']
        self.assertIsNone(rows[-1]['cder_count']); self.assertEqual(rows[-2]['cber_count'],0)

    def test_complete_requires_reconciliation_and_zero_corroboration(self):
        for changes, error in [({'reconciled_count':''},'reconciled_count'),
                               ({'reconciled_count':'2'},'differs'),
                               ({'reconciliation_source_url':'https://example.org/x'},'FDA source')]:
            with self.subTest(changes=changes):
                self.write(self.coverage,f.COVERAGE_FIELDS+f.COVERAGE_RECONCILIATION_FIELDS,[dict(self.cover,**changes)])
                with self.assertRaisesRegex(ValueError,error): self.build()
        self.write(self.events,f.EVENT_FIELDS,[])
        self.write(self.coverage,f.COVERAGE_FIELDS+f.COVERAGE_RECONCILIATION_FIELDS,[dict(self.cover,reconciled_count='0')])
        with self.assertRaisesRegex(ValueError,'additional distinct FDA source'): self.build()

    def test_old_coverage_header_works_for_partial_but_not_complete(self):
        self.write(self.coverage,f.COVERAGE_FIELDS,[{k:v for k,v in dict(self.cover,coverage_status='partial').items() if k in f.COVERAGE_FIELDS}])
        self.assertIsNone(self.build()[4]['years'][-1]['cder_count'])
        self.write(self.coverage,f.COVERAGE_FIELDS,[{k:v for k,v in self.cover.items() if k in f.COVERAGE_FIELDS}])
        with self.assertRaisesRegex(ValueError,'reconciled_count'): self.build()

    def test_future_event_fails_and_crosswalk_is_validated(self):
        self.write(self.events,f.EVENT_FIELDS,[dict(self.base,approval_date='2026-12-30')])
        with self.assertRaisesRegex(ValueError,'outside declared cutoff'): self.build()
        self.write(self.events,f.EVENT_FIELDS,[self.base])
        baseline=self.root/'baseline.sqlite'
        with closing(sqlite3.connect(baseline)) as db, db:
            db.execute('create table drugs (drug_id text primary key)'); db.execute("insert into drugs values ('D1')")
        path=self.root/'mapping.csv'
        self.write(path,f.MATCH_FIELDS,[{'event_id':'ev-1','drug_id':'D2','match_status':'verified',
             'identity_basis':'application and ingredient','source_url':'https://www.fda.gov/example','notes':''}])
        with self.assertRaisesRegex(ValueError,'missing from baseline'):
            f.build(self.events,self.coverage,'2026-12-29',path,baseline)

if __name__=='__main__': unittest.main()
