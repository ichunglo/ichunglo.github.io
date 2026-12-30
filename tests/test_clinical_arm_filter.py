import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from clinical_arm_filter import intervention_eligible

def study(arm_type='EXPERIMENTAL', description='', intervention_name='Drug A', other_names=None):
    return {'protocolSection': {'armsInterventionsModule': {
        'armGroups': [{'label':'Study arm', 'type':arm_type, 'description':description,
                       'interventionNames':['Drug: '+intervention_name]}],
        'interventions': [{'type':'DRUG', 'name':intervention_name,
                           'otherNames':other_names or [], 'armGroupLabels':['Study arm']}]}}}

class ArmFilterTests(unittest.TestCase):
    def check(self, value, source='Drug A', names=('Drug A',)):
        return intervention_eligible(value, source, names, lambda x:x)

    def test_experimental_intervention(self):
        result, reason = self.check(study())
        self.assertEqual(reason, 'eligible')
        self.assertEqual(result['arm_type'], 'EXPERIMENTAL')

    def test_comparator_and_background_are_not_promoted(self):
        self.assertIsNone(self.check(study('ACTIVE_COMPARATOR'))[0])
        self.assertIsNone(self.check(study(description='given as a conditioning regimen'))[0])
        self.assertIsNone(self.check(study(description='Drug A + Drug B'))[0])

    def test_experimental_arm_with_two_drugs_excluded(self):
        value = study()
        module = value['protocolSection']['armsInterventionsModule']
        module['armGroups'][0]['interventionNames'].append('Drug: Drug B')
        module['interventions'].append({'type':'DRUG','name':'Drug B','armGroupLabels':['Study arm']})
        self.assertIsNone(self.check(value)[0])

    def test_alias_must_match_drug_identity_not_just_source_code(self):
        value = study(intervention_name='ABI-009', other_names=['nab-rapamycin'])
        self.assertIsNone(self.check(value, 'ABI-009', ('human albumin',))[0])

    def test_missing_or_mixed_arm_is_held(self):
        value = study(); value['protocolSection']['armsInterventionsModule']['armGroups'] = []
        self.assertIsNone(self.check(value)[0])
        value = study(); value['protocolSection']['armsInterventionsModule']['armGroups'].append(
            {'label':'Control','type':'ACTIVE_COMPARATOR','interventionNames':['Drug: Drug A']})
        self.assertIsNone(self.check(value)[0])

if __name__ == '__main__':
    unittest.main()
