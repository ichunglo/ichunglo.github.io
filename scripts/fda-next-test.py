import csv, importlib.util, json, unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fda_next',P/'scripts/fda-next-match.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ScreenChecks(unittest.TestCase):
 def test_mixtures_and_salt(self):
  self.assertFalse(m.single('DIENOGEST; ESTRADIOL VALERATE'))
  self.assertFalse(m.single('A + B'))
  self.assertTrue(m.single('FITUSIRAN SODIUM'))
  self.assertEqual(m.root('fitusiran sodium'),'fitusiran')
  self.assertNotEqual(m.root('trastuzumab deruxtecan'), 'trastuzumab')
 def test_persisted_evidence(self):
  with (P/'data/unified-landscape/fda-next-decisions.csv').open(encoding='utf8',newline='') as f:d={x['drug_key']:x for x in csv.DictReader(f)}
  with (P/'data/unified-landscape/fda-next-evidence.csv').open(encoding='utf8',newline='') as f:e=list(csv.DictReader(f))
  self.assertEqual(len(d),871)
  for key in ('fitusiran','alendronic acid'):
   self.assertEqual(d[key]['decision'],'verified_label_alias');self.assertTrue(d[key]['identity_url']);self.assertTrue(d[key]['openfda_url'])
  for key in ('cholecalciferol','dienogest','estetrol','imipenem'):self.assertEqual(d[key]['decision'],'hold')
  for x in e:
   if x['decision'].startswith('verified_'):
    self.assertTrue(m.single(x['fda_ingredient']));self.assertFalse(x['duplicate_identity_keys']);self.assertTrue(x['openfda_url'])
if __name__=='__main__':unittest.main()
