"""Integrity and scope checks for the dated FDA dashboard release."""
import json
import csv
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


class ReleaseTest(unittest.TestCase):
    def test_counts_and_incomplete_coverage(self):
        data=json.loads((ROOT/'data/generated/fda-2026-annual.json').read_text(encoding='utf8'))
        self.assertEqual([r['year'] for r in data['years']],list(range(2015,2027)))
        self.assertEqual([r['cder_official_count'] for r in data['years']], [45,22,46,59,48,53,50,37,55,50,46,61])
        self.assertTrue(all(r['cber_count'] is None and r['total_count'] is None for r in data['years']))
        products=data['products'];self.assertEqual(len(products),390)
        self.assertEqual(sum(p['center']=='CDER' for p in products),347)
        self.assertEqual(sum(p['center']=='CBER' for p in products),43)
        self.assertEqual([r['cber_documented_count'] for r in data['years']],[1,1,3,0,1,1,4,5,7,7,5,8])
        self.assertEqual([r['cber_documented_count'] for r in data['years'][-4:]], [7,7,5,8])
        self.assertEqual(data['years'][-1]['cber_documented_count'],8)
        self.assertEqual(len({p['event_id'] for p in products}),390)
        self.assertTrue(all(2015<=int(p['approval_date'][:4])<=2026 and '.fda.gov/' in p['source_url'] for p in products))
        maci=[p for p in products if p['product_name']=='MACI']
        self.assertEqual(len(maci),1)
        self.assertEqual(maci[0]['approval_date'],'2016-12-13')
        review=json.loads((ROOT/'data/fda-2026-curation/cder-2021-2025-review-report.json').read_text(encoding='utf8'))
        self.assertEqual(review['matched_products'],238)
        self.assertEqual(review['mismatches'],[])
        self.assertEqual(review['missing_products'],[])
        report=json.loads((ROOT/'data/fda-2026-curation/cder-2019-review-report.json').read_text(encoding='utf8'))
        self.assertEqual((report['appendix_records'],report['existing_confirmed'],report['new_products']),(48,26,22))
        self.assertEqual(report['mismatches'],[])
        self.assertEqual(sum(p['center']=='CDER' and p['approval_date'].startswith('2019') for p in products),48)
        y2019=next(r for r in data['years'] if r['year']==2019)
        self.assertEqual((y2019['cder_coverage'],y2019['cder_count']),('complete',48))
        with (ROOT/'data/fda-2026-curation/historical-cber-2022-inventory-v2.csv').open(encoding='utf8',newline='') as f:
            inv=list(csv.DictReader(f))
        rebyota=next(r for r in inv if r['product']=='REBYOTA')
        self.assertEqual(rebyota['disposition'],'exclude_selected_chart_scope')
        self.assertFalse(any(p['product_name']=='REBYOTA' for p in products))

    def test_fda_overlay_only_uses_reviewed_matches(self):
        data=json.loads((ROOT/'data/generated/audited-landscape-fda2026.json').read_text(encoding='utf8'))
        drugs=[d for d in data['drugs'] if d.get('fda_2026')]
        self.assertEqual(len(drugs),17)
        self.assertTrue(all(d['approved'] and d['fda'] for d in drugs))
        with (ROOT/'data/fda-2026-curation/curated-crosswalk-v2.csv').open(encoding='utf8',newline='') as f:
            matches=list(csv.DictReader(f))
        self.assertEqual(sum(r['match_status']=='verified' for r in matches),17)
        self.assertEqual(sum(r['match_status']=='candidate' for r in matches),0)
        self.assertEqual({d['id'] for d in drugs},{r['drug_id'] for r in matches if r['match_status']=='verified'})


if __name__=='__main__':unittest.main()
