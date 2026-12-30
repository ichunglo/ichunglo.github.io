"""Capture registry arm data for Open Targets study IDs, with per-year checkpoints."""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import time
from pathlib import Path

import duckdb
import requests

URL = 'https://clinicaltrials.gov/api/v2/studies'
FIELDS = ('NCTId,StartDate,ArmGroupLabel,ArmGroupType,ArmGroupInterventionName,'
          'ArmGroupDescription,InterventionType,InterventionName,InterventionOtherName,'
          'InterventionArmGroupLabel,InterventionDescription')

def get_json(url, **kwargs):
    for attempt in range(6):
        try:
            response = requests.get(url, timeout=60, **kwargs)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            if attempt == 5:
                raise
            time.sleep(2 ** attempt)

def collect_year(year, ids, out, data_timestamp):
    path = out / f'arms-{year}.jsonl'
    stamp = out / f'arms-{year}.done.json'
    if path.exists() and stamp.exists():
        meta = json.loads(stamp.read_text(encoding='utf8'))
        if meta.get('data_timestamp') == data_timestamp and hashlib.sha256(path.read_bytes()).hexdigest() == meta['sha256']:
            return meta
    query = (f'AREA[StartDate]RANGE[{year}-01-01,{year}-12-31] AND '
             'AREA[StudyType]INTERVENTIONAL AND (AREA[Phase]PHASE1 OR '
             'AREA[Phase]PHASE2 OR AREA[Phase]PHASE3 OR AREA[Phase]EARLY_PHASE1)')
    params = {'query.term': query, 'fields': FIELDS, 'pageSize': 1000, 'countTotal': 'true'}
    temp = out / f'arms-{year}.partial'
    pages = matched = 0
    with temp.open('w', encoding='utf8', newline='\n') as handle:
        while True:
            result = get_json(URL, params=params)
            pages += 1
            for study in result.get('studies', []):
                nct = study.get('protocolSection', {}).get('identificationModule', {}).get('nctId', '').lower()
                if nct in ids:
                    handle.write(json.dumps(study, ensure_ascii=False, separators=(',', ':')) + '\n')
                    matched += 1
            token = result.get('nextPageToken')
            if not token:
                break
            params['pageToken'] = token
    temp.replace(path)
    meta = {'year': year, 'query': query, 'pages': pages, 'matched_studies': matched, 'data_timestamp': data_timestamp,
            'retrieved_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    stamp.write_text(json.dumps(meta, indent=2) + '\n', encoding='utf8')
    print(f'{year}: {matched} matched studies, {pages} pages', flush=True)
    return meta

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-dir', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    query = """select distinct id from read_parquet(?) where source='ClinicalTrials.gov'
      and trialStudyType='INTERVENTIONAL' and trialStartDate between '2015-01-01' and '2026-12-31'
      and len(qualityControls)=0 and len(drugs)=1"""
    ids = {x[0].lower() for x in duckdb.connect().execute(query, [str(args.input_dir/'clinical_report.parquet')]).fetchall()}
    before = get_json('https://clinicaltrials.gov/api/v2/version')
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        years = list(pool.map(lambda y: collect_year(y, ids, args.out, before.get('dataTimestamp')), range(2015, 2027)))
    after = get_json('https://clinicaltrials.gov/api/v2/version')
    manifest = {'source': 'https://clinicaltrials.gov/api/v2/studies', 'fields': FIELDS,
                'version_before': before, 'version_after': after, 'years': years,
                'source_candidate_studies': len(ids)}
    (args.out/'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')
    if before.get('dataTimestamp') != after.get('dataTimestamp'):
        raise ValueError('ClinicalTrials.gov data changed during collection; repeat for a consistent snapshot.')
    print('Completed:', sum(y['matched_studies'] for y in years), 'matched studies', flush=True)

if __name__ == '__main__':
    main()
