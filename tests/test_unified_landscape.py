import csv
import hashlib
import json
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class UnifiedLandscapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/'data/generated/unified-drug-target-landscape-2015-2026.json').read_text(encoding='utf8'))
        cls.drugs={d['key']:d for d in cls.data['drugs']}
        cls.visible=[d for d in cls.data['drugs'] if d['website_included']]

    def test_all_records_preserved_and_keys_unique(self):
        original=json.loads((ROOT/'data/generated/opentargets-single-agent-2026.json').read_text(encoding='utf8'))
        self.assertTrue({x['key'] for x in original['drugs']}.issubset(self.drugs))
        self.assertEqual(len(self.drugs),len(self.data['drugs']))
        source_ids=[sid for d in self.data['drugs'] for sid in d['source_ids']]
        self.assertEqual(len(source_ids),len(set(source_ids)))
        self.assertEqual((self.data['meta']['start'],self.data['meta']['end']),(2015,2026))

    def test_historical_additions_are_identified_and_supported(self):
        additions=[d for d in self.data['drugs'] if d.get('_historical_id')]
        self.assertEqual(len(additions),self.data['meta']['counts']['historical_records_added'])
        self.assertTrue(all(d['has_trial'] and d['trial_evidence'][0]['arm_type']=='EXPERIMENTAL' for d in additions))
        self.assertIn('opnurasib',set(self.drugs))
        self.assertNotIn('prademagene zamikeracel',self.drugs)
        self.assertNotIn('mosnodenvir',self.drugs)

    def test_website_excludes_unclear_and_non_target(self):
        self.assertTrue(all(x['target']['id'] not in ('unclear','non_target') for x in self.visible))
        self.assertFalse(self.drugs['cannabidiol']['website_included'])
        self.assertNotIn('sodium chloride',self.drugs)
        self.assertNotIn('albumin human',self.drugs)
        self.assertEqual(len(self.visible),self.data['meta']['counts']['website_drugs'])

    def test_regulatory_conflicts_resolved_and_original_preserved(self):
        for key in ('alteplase','reteplase','tenecteplase'):
            self.assertEqual(self.drugs[key]['target']['gene'],'PLG')
            self.assertEqual(self.drugs[key]['unified_sources']['original_target']['gene'],'PLAT')
            self.assertTrue(self.drugs[key]['target_evidence']['source_url'].startswith('https://'))
        self.assertEqual(self.drugs['margetuximab']['target']['gene'],'ERBB2')

    def test_bulk_fda_and_target_audit(self):
        for key, year in [('lorundrostat',2026),('tirabrutinib',2026),('obecabtagene autoleucel',2024),('exagamglogene autotemcel',2023)]:
            drug=self.drugs[key]
            self.assertTrue(drug['has_fda_window'])
            self.assertEqual(drug['first_fda_year'],year)
            self.assertTrue(drug['fda_window_evidence'][0]['url'].startswith('https://www.fda.gov/'))
        for key in ('afatinib','amivantamab','cadonilimab','ivonescimab','retatrutide','lorigerlimab','volrustomig','vudalimab','nm-21-1480','trametinib'):
            drug=self.drugs[key]
            self.assertTrue(drug['website_included'])
            self.assertTrue(drug['target']['id'].startswith('group:'))
            self.assertTrue(drug['target_evidence']['source_url'].startswith('https://'))
        self.assertFalse(self.drugs['pidilizumab']['website_included'])
        self.assertEqual(self.drugs['trametinib']['first_fda_year'],2013)
        self.assertTrue(self.drugs['trametinib']['has_fda'])
        self.assertIn('BRAF V600E',self.drugs['trametinib']['fda_verified_indication']['name'])
        self.assertFalse(self.drugs['trametinib']['has_fda_window'])
        self.assertEqual(self.drugs['bupivacaine']['first_fda_year'],1972)
        self.assertIn('lymphoma',self.drugs['tirabrutinib']['fda_reported_indication']['name'])
        self.assertEqual(self.data['meta']['counts']['fda_2026_approval_indications'],7)
        self.assertEqual(self.data['meta']['counts']['fda_verified_product_additions'],12)
        self.assertEqual(self.data['meta']['counts']['historical_alias_candidate_records'],373)
        self.assertTrue(self.drugs['abiraterone']['unified_sources']['additional_historical_alias_candidates'])

    def test_all_graph_counts_reconcile(self):
        groups=defaultdict(list)
        for d in self.visible:groups[d['target']['id']].append(d)
        self.assertEqual(set(groups),{x['id'] for x in self.data['targets']})
        for t in self.data['targets']:
            ds=groups[t['id']]
            self.assertEqual(t['drug_count'],len(ds))
            self.assertEqual(t['trial_count'],sum(bool(x['has_trial']) for x in ds))
            self.assertEqual(t['fda_count'],sum(bool(x['has_fda'] and x['first_fda_year']<=2026) for x in ds))
            self.assertEqual(t['fda_window_count'],sum(bool(x['has_fda_window']) for x in ds))
        self.assertEqual(sum(d['has_fda'] and d['first_fda_year']<=2026 for d in self.visible),self.data['meta']['counts']['website_fda_drugs'])
        self.assertEqual(sum(d['has_fda_window'] for d in self.visible),self.data['meta']['counts']['website_fda_window_drugs'])

    def test_older_approval_is_counted_but_not_in_annual_window(self):
        drug=self.drugs['trametinib']
        target=next(t for t in self.data['targets'] if t['id']==drug['target']['id'])
        self.assertTrue(drug['has_fda'])
        self.assertFalse(drug['has_fda_window'])
        self.assertGreaterEqual(target['fda_count'],1)

    def test_all_years_fda_matches_have_auditable_product_evidence(self):
        with (ROOT/'data/unified-landscape/fda-all-years-confirmed.csv').open(encoding='utf8',newline='') as f:
            matches=list(csv.DictReader(f))
        self.assertEqual(len({row['drug_key'] for row in matches}),len(matches))
        for row in matches:
            drug=self.drugs[row['drug_key']]
            self.assertEqual(set(row['source_ids'].split('|')),set(drug['source_ids']))
            self.assertTrue(drug['has_fda'])
            self.assertEqual(drug['first_fda_year'],int(row['approval_date'][:4]))
            self.assertEqual(drug['fda_evidence'][0]['url'],row['source_url'])
        self.assertEqual(self.drugs['eltrombopag']['first_fda_year'],2008)
        self.assertFalse(self.drugs['eltrombopag']['has_fda_window'])
        self.assertEqual(self.drugs['tisagenlecleucel']['first_fda_year'],2017)
        self.assertEqual(self.drugs['onasemnogene abeparvovec']['first_fda_year'],2019)
        self.assertFalse(self.drugs['remestemcel-l']['has_fda'])

    def test_reviewed_salts_are_one_visible_drug(self):
        with (ROOT/'data/unified-landscape/fda-salt-identity-merges.csv').open(encoding='utf8',newline='') as f:
            merges=list(csv.DictReader(f))
        self.assertEqual(len(merges),9)
        for row in merges:
            parent=self.drugs[row['canonical_key']];salt=self.drugs[row['duplicate_key']]
            self.assertEqual(salt['merged_into'],parent['key'])
            self.assertFalse(salt['website_included'])
            self.assertTrue(parent['has_fda'])
            self.assertEqual(parent['first_fda_year'],int(row['approval_date'][:4]))
            self.assertIn(salt['key'],[r['drug_key'] for r in parent['merged_source_records']])
            self.assertEqual(parent['target']['id'],salt['target']['id'])
        enlicitide=self.drugs['enlicitide']
        studies=[x['id'] for x in enlicitide['trial_evidence']]
        self.assertEqual(len(studies),len(set(studies)))
        self.assertEqual(enlicitide['trial_count'],len(studies))
        self.assertEqual(enlicitide['trial_count'],5)

    def test_gene_delivery_is_not_mislabeled_as_binding_target(self):
        roctavian=self.drugs['valoctocogene roxaparvovec']
        self.assertFalse(roctavian['website_included'])
        self.assertEqual(roctavian['target']['id'],'non_target')
        self.assertEqual(roctavian['target_evidence']['supplied_gene'],'F8')
        adstiladrin=self.drugs['nadofaragene firadenovec']
        self.assertFalse(adstiladrin['website_included'])
        self.assertEqual(adstiladrin['target']['id'],'unclear')
        altuviiio=self.drugs['efanesoctocog alfa']
        self.assertTrue(altuviiio['has_fda'])
        self.assertFalse(altuviiio['website_included'])
        self.assertEqual(altuviiio['target']['id'],'non_target')
        self.assertFalse(self.drugs['apadamtase alfa']['website_included'])
        self.assertFalse(self.drugs['apadamtase alfa']['has_fda'])
        for key in ('albutrepenonacog alfa','turoctocog alfa','nonacog beta pegol'):
            self.assertTrue(self.drugs[key]['has_fda'])
            self.assertFalse(self.drugs[key]['website_included'])
            self.assertEqual(self.drugs[key]['target']['id'],'non_target')

    def test_old_fda_approval_and_combination_hold(self):
        drug=self.drugs['clopidogrel']
        self.assertTrue(drug['website_included'])
        self.assertTrue(drug['has_fda'])
        self.assertEqual(drug['first_fda_year'],1997)
        self.assertFalse(drug['has_fda_window'])
        self.assertFalse(self.drugs['estetrol']['has_fda'])
        self.assertEqual(self.drugs['lutropin alfa']['fda_approval_status'],'withdrawn')
        self.assertEqual(self.drugs['lutropin alfa']['fda_status_date'],'2016-04-12')
        toxin=self.drugs['botulinum toxin type a']
        self.assertEqual(toxin['source_reported_name'],'Nuceiva')
        self.assertIn('product unspecified',toxin['name'])
        self.assertFalse(toxin['has_fda'])

    def test_fda_coverage_checkpoint_matches_visible_cohort(self):
        with (ROOT/'data/unified-landscape/fda-visible-coverage-20261231.csv').open(encoding='utf8',newline='') as f:
            rows=list(csv.DictReader(f))
        summary=json.loads((ROOT/'data/unified-landscape/fda-visible-coverage-20261231.json').read_text(encoding='utf8'))
        self.assertEqual({r['drug_key'] for r in rows},{d['key'] for d in self.visible})
        self.assertEqual(Counter(r['fda_coverage'] for r in rows),Counter(summary['counts']))
        raw=(ROOT/'data/generated/unified-drug-target-landscape-2015-2026.json').read_bytes().replace(b'\r\n',b'\n')
        self.assertEqual(hashlib.sha256(raw).hexdigest(),summary['input_dataset_sha256_lf'])
        self.assertEqual(sum(r['fda_coverage']=='FDA approval recorded' for r in rows),self.data['meta']['counts']['website_fda_drugs'])

    def test_source_hashes_and_audit_coverage(self):
        manifest=json.loads((ROOT/'data/unified-landscape/manifest.json').read_text(encoding='utf8'))
        for key,path in manifest['input_paths'].items():
            self.assertEqual(hashlib.sha256((ROOT/path).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),manifest['input_sha256'][key])
        with (ROOT/'data/unified-landscape/merge-audit.csv').open(encoding='utf8',newline='') as f:
            audit=list(csv.DictReader(f))
        self.assertEqual({x['drug_key'] for x in audit},set(self.drugs))
        with (ROOT/'data/unified-landscape/historical-drug-crosswalk.csv').open(encoding='utf8',newline='') as f:
            self.assertEqual(sum(1 for _ in csv.DictReader(f)),manifest['historical_drugs_preserved_in_source'])

    def test_webpage_uses_one_dataset_without_legacy_panels(self):
        page=(ROOT/'posts/2026-10-02-drug-target-landscape/index.qmd').read_text(encoding='utf8')
        script=(ROOT/'posts/2026-10-02-drug-target-landscape/unified-dashboard.js').read_text(encoding='utf8')
        self.assertIn('unified-dashboard.js',page)
        self.assertNotIn('Earlier combined-source target analysis',page)
        self.assertNotIn('Show drugs with unknown targets',script)
        self.assertNotIn('Show non-targeted therapies',script)
        self.assertEqual(script.count('fetch('),1)
        self.assertIn('unified-drug-target-landscape-2015-2026.json',script)

if __name__=='__main__': unittest.main()
