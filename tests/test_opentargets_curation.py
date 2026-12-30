import json
import unittest
from collections import defaultdict
from pathlib import Path

class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / 'data/generated/opentargets-single-agent-2026.json'
        cls.data = json.loads(path.read_text(encoding='utf8'))
        cls.drugs = {d['key']: d for d in cls.data['drugs']}

    def test_sources_and_classifications(self):
        for name, gene in [('guselkumab','IL23A'), ('trastuzumab deruxtecan','ERBB2'), ('sacituzumab govitecan','TACSTD2')]:
            drug = self.drugs[name]
            self.assertEqual(drug['target']['gene'], gene)
            self.assertIn('accessdata.fda.gov', drug['target_evidence']['source_url'])
        for name in ('paclitaxel','doxorubicin','cisplatin'):
            self.assertEqual(self.drugs[name]['target']['id'],'non_target')
            self.assertIn('seer.cancer.gov', self.drugs[name]['target_evidence']['source_url'])
        self.assertTrue(self.drugs['omeprazole']['target']['id'].startswith('group:'))
        self.assertGreater(len(self.drugs['omeprazole']['target_evidence']['member_target_ids']),1)
        self.assertEqual(self.drugs['ruxolitinib']['target']['name'],'JAK1 / JAK2')
        self.assertIn('accessdata.fda.gov', self.drugs['ruxolitinib']['target_evidence']['source_url'])
        self.assertEqual(self.drugs['methoxsalen']['target']['class'],'Non-protein target')
        self.assertEqual(self.drugs['amphotericin b']['target']['name'],'Fungal ergosterol')
        self.assertEqual(self.drugs['alectinib']['target']['gene'],'ALK')
        self.assertEqual(self.drugs['imatinib']['target']['id'],'unclear')
        self.assertEqual(self.drugs['tirzepatide']['target']['name'],'GIPR / GLP1R')
        self.assertEqual(self.drugs['pembrolizumab']['first_fda_year'],2014)
        self.assertNotIn('hydrocodone bitartrate',self.drugs)

    def test_recent_curated_evidence(self):
        self.assertEqual(self.drugs['emavusertib']['target']['gene'], 'IRAK4')
        self.assertEqual(self.drugs['pemigatinib']['target']['name'], 'FGFR1 / FGFR2 / FGFR3')
        self.assertEqual(len(self.drugs['pemigatinib']['target_evidence']['member_target_ids']), 3)
        self.assertEqual(self.drugs['teicoplanin']['target']['class'], 'Non-protein target')
        self.assertEqual(self.drugs['linsitinib']['target']['name'], 'IGF1R / INSR')

    def test_non_targeted_uses_are_separate_from_unknown(self):
        for key in ('sodium chloride', 'albumin human', 'dextrose'):
            self.assertNotIn(key, self.drugs)
        for key in ('curcumin', 'pirfenidone'):
            self.assertEqual(self.drugs[key]['target']['id'], 'unclear')
        self.assertFalse(any(t['id'] == 'non_target' for t in self.data['targets']))

    def test_rankings_reconcile(self):
        groups = defaultdict(list)
        for drug in self.data['drugs']:
            groups[drug['target']['id']].append(drug)
        for target in self.data['targets']:
            drugs = groups[target['id']]
            self.assertEqual(target['trial_count'],sum(d['has_trial'] for d in drugs))
            self.assertEqual(target['fda_count'],sum(d['has_fda_window'] for d in drugs))

    def test_period_and_registry_evidence(self):
        self.assertEqual((self.data['meta']['start'], self.data['meta']['end']), (2015, 2026))
        for drug in self.data['drugs']:
            self.assertTrue(drug['has_trial'] or drug['has_fda_window'])
            for trial in drug['trial_evidence']:
                self.assertEqual(trial['arm_type'], 'EXPERIMENTAL')
                self.assertTrue(2015 <= trial['year'] <= 2026)
                self.assertTrue(trial['intervention_name'])

if __name__ == '__main__':
    unittest.main()
