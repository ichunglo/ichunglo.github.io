"""Validate the isolated historical bulk results against their source snapshots."""
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
load = lambda p: json.loads(p.read_text(encoding='utf8'))
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def matches_recorded_text_hash(path, expected):
    # Saved snapshot hashes were taken on Windows. Git may check the same text
    # out with LF on Linux, so accept either consistent line-ending encoding.
    normalized = path.read_bytes().replace(b'\r\n', b'\n')
    return expected in {hashlib.sha256(normalized).hexdigest(),
                        hashlib.sha256(normalized.replace(b'\n', b'\r\n')).hexdigest()}
bulk = load(DATA / 'unified-landscape/historical-bulk-additions.json')
base = load(DATA / 'generated/opentargets-single-agent-2026.json')['drugs']
prior = load(DATA / 'unified-landscape/historical-enrichment.json')['drugs']
assert matches_recorded_text_hash(DATA / 'generated/opentargets-single-agent-2026.json', bulk['base_cohort_sha256'])
assert matches_recorded_text_hash(DATA / 'unified-landscape/historical-enrichment.json', bulk['prior_enrichment_sha256'])
assert matches_recorded_text_hash(DATA / 'generated/audited-landscape-fda2026.json', bulk['historical_source_sha256'])
occupied_ids = {i for d in base + prior for i in d['source_ids']}
occupied_keys = {d['key'] for d in base + prior}
new_ids, new_keys, new_history = set(), set(), set()
for d in bulk['drugs']:
    assert len(d['source_ids']) == 1 and d['source_ids'][0] not in occupied_ids | new_ids
    assert d['key'] not in occupied_keys | new_keys and d['_historical_id'] not in new_history
    new_ids.update(d['source_ids']); new_keys.add(d['key']); new_history.add(d['_historical_id'])
    evidence = d['target_evidence']
    assert evidence['historical_link']['primary'] and evidence['historical_link']['association_clinical']
    assert any(r['mechanism_or_role'].casefold() == 'primary' for r in evidence['historical_source_rows'])
    assert {t for r in evidence['opentargets_mechanisms'] for t in r['targets']} == {d['target']['id']}
    assert d['has_trial'] and d['trial_count'] >= len(d['trial_evidence']) > 0
    for trial in d['trial_evidence']:
        assert 2015 <= trial['year'] <= 2026 and trial['arm_type'] == 'EXPERIMENTAL'
        assert trial['opentargets_trial_report']['drug_id'] == d['source_ids'][0]
with (DATA / 'unified-landscape/historical-bulk-screen.csv').open(encoding='utf8', newline='') as f:
    rows = list(csv.DictReader(f))
assert len({r['historical_id'] for r in rows}) == len(rows)
accepted = {r['historical_id'] for r in rows if r['decision'].startswith('added:')}
assert accepted == new_history
print('Validated', len(rows), 'historical dispositions and', len(new_history), 'additions')
print(dict(collections.Counter(r['decision'] for r in rows)))
