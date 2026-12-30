"""Snapshot recent ClinicalTrials.gov studies and make an exact-name candidate overlay.

Candidate intervention names do not verify identity, target, first clinical entry,
or a study's role in development. The audited base database is never modified.
"""
import argparse
import gzip
import hashlib
import json
import re
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent / 'The Envolving Landscape of Drug Targets' / 'TTD' / 'codex-analysis' / 'unified-historical-v6' / 'unified-drug-targets.sqlite'
OUT = ROOT / 'data' / 'intake' / 'clinicaltrials-2025-2026'
API = 'https://clinicaltrials.gov/api/v2/studies'
QUERY = 'AREA[StartDate]RANGE[2025-01-01,2026-12-29] AND AREA[StudyType]INTERVENTIONAL AND (AREA[InterventionType]DRUG OR AREA[InterventionType]BIOLOGICAL)'
FIELDS = 'NCTId,BriefTitle,OverallStatus,StartDate,StartDateType,StudyType,Phase,Condition,InterventionName,InterventionOtherName,InterventionType'


def norm(value):
    return ' '.join(str(value or '').casefold().split())


def collect(out):
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / 'download-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf8')) if manifest_path.exists() else {
        'api': API, 'query': QUERY, 'fields': FIELDS, 'pages': [], 'complete': False,
        'start_date_window': ['2025-01-01', '2026-12-29'],
        'note': 'Date is the registry study start, not verified first drug clinical entry. Drug names are candidate matches.'}
    if manifest['query'] != QUERY or manifest['fields'] != FIELDS:
        raise ValueError('Existing checkpoint has different query')
    if manifest['complete']:
        return manifest
    token = manifest['pages'][-1]['next_page_token'] if manifest['pages'] else None
    session = requests.Session()
    while True:
        params = {'filter.advanced': QUERY, 'fields': FIELDS, 'pageSize': 1000, 'countTotal': 'true'}
        if token: params['pageToken'] = token
        for attempt in range(5):
            try:
                response = session.get(API, params=params, timeout=100)
                response.raise_for_status(); body = response.json(); break
            except (requests.RequestException, ValueError):
                if attempt == 4: raise
                time.sleep(min(2 ** attempt, 10))
        items = body.get('studies', [])
        name = f"page-{len(manifest['pages']) + 1:04d}.json.gz"
        path = out / name
        if path.exists(): raise FileExistsError(f'Untracked page exists: {path}')
        with gzip.open(path, 'wt', encoding='utf8') as f: json.dump(body, f, ensure_ascii=True, separators=(',', ':'))
        token = body.get('nextPageToken')
        manifest['pages'].append({'file': name, 'count': len(items), 'next_page_token': token,
                                  'total_count': body.get('totalCount'), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        manifest['retrieved_utc'] = datetime.now(timezone.utc).isoformat()
        manifest['complete'] = not bool(token)
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')
        print('page', len(manifest['pages']), 'studies', sum(p['count'] for p in manifest['pages']),
              'of', body.get('totalCount'), flush=True)
        if not token: break
    if manifest['pages'][0]['total_count'] != sum(p['count'] for p in manifest['pages']):
        raise ValueError('Study count does not match the registry total; candidate build withheld')
    return manifest


def build_candidates(out, manifest, base, suffix=''):
    if not manifest['complete']: raise ValueError('Registry download is incomplete')
    aliases = defaultdict(set)
    with sqlite3.connect(base.resolve().as_uri()+'?mode=ro', uri=True) as db:
        for drug_id, name in db.execute('SELECT drug_id, drug_name FROM drugs UNION SELECT drug_id, alias FROM drug_aliases'):
            n = norm(name)
            if len(n) >= 5 and n not in {'placebo', 'standard treatment', 'standard of care', 'control', 'chemotherapy'}:
                aliases[n].add(drug_id)
        target_counts = dict(db.execute('SELECT drug_id, COUNT(DISTINCT target_id) FROM relationships GROUP BY drug_id'))
    if suffix and not re.fullmatch(r'[a-zA-Z0-9_-]+', suffix): raise ValueError('Invalid candidate suffix')
    dest = out / f'name-match-candidates{suffix}.sqlite'
    if dest.exists(): raise FileExistsError(f'Candidate file already exists: {dest}')
    db = sqlite3.connect(dest)
    db.executescript('''CREATE TABLE study(nct_id TEXT PRIMARY KEY, title TEXT, start_date TEXT, start_date_type TEXT,
      study_status TEXT, phases_json TEXT, conditions_json TEXT, source_url TEXT);
      CREATE TABLE candidate(nct_id TEXT, drug_id TEXT, intervention_name TEXT, matched_alias TEXT,
      intervention_type TEXT, existing_target_count INTEGER, PRIMARY KEY(nct_id,drug_id,intervention_name,matched_alias));
      CREATE TABLE ambiguous_alias(alias TEXT, drug_id TEXT, PRIMARY KEY(alias,drug_id));''')
    seen = set(); ambiguous = set(); skipped_placebo = 0; phases = {'PHASE1','PHASE2','PHASE3','PHASE4','EARLY_PHASE1'}
    for page in manifest['pages']:
        path = out/page['file']
        if hashlib.sha256(path.read_bytes()).hexdigest() != page['sha256']: raise ValueError('Page hash mismatch: '+str(path))
        with gzip.open(path, 'rt', encoding='utf8') as f: payload = json.load(f)
        for study in payload['studies']:
            p = study['protocolSection']; ident = p.get('identificationModule', {}); nct = ident.get('nctId')
            if not nct or nct in seen: raise ValueError('Missing or duplicate NCT identifier: '+str(nct))
            seen.add(nct)
            phase = p.get('designModule', {}).get('phases', [])
            if not set(phase)&phases: continue
            status = p.get('statusModule', {}); start = status.get('startDateStruct', {})
            for intervention in p.get('armsInterventionsModule', {}).get('interventions', []):
                if intervention.get('type') not in ('DRUG','BIOLOGICAL'): continue
                if re.search(r'\bplacebo\b',intervention.get('name',''),re.I):
                    skipped_placebo += 1
                    continue
                for name in [intervention.get('name',''), *(intervention.get('otherNames') or [])]:
                    n = norm(name); ids = aliases.get(n, set())
                    if len(ids)>1: ambiguous.add(n); continue
                    if not ids: continue
                    drug = next(iter(ids))
                    if drug not in target_counts: continue
                    db.execute('INSERT OR IGNORE INTO study VALUES(?,?,?,?,?,?,?,?)',
                      (nct,ident.get('briefTitle',''),start.get('date',''),start.get('type',''),status.get('overallStatus',''),
                       json.dumps(phase),json.dumps(p.get('conditionsModule',{}).get('conditions',[]),ensure_ascii=False),
                       'https://clinicaltrials.gov/study/'+nct))
                    db.execute('INSERT OR IGNORE INTO candidate VALUES(?,?,?,?,?,?)',
                      (nct,drug,intervention.get('name',''),name,intervention['type'],target_counts[drug]))
    db.executemany('INSERT INTO ambiguous_alias VALUES (?,?)',[(alias,drug) for alias in sorted(ambiguous) for drug in sorted(aliases[alias])])
    db.commit()
    metrics = {'downloaded_studies':len(seen),'matched_studies':db.execute('select count(*) from study').fetchone()[0],
       'candidate_drugs':db.execute('select count(distinct drug_id) from candidate').fetchone()[0],
       'candidate_rows':db.execute('select count(*) from candidate').fetchone()[0],
       'distinct_study_drug_pairs':db.execute("select count(*) from (select distinct nct_id,drug_id from candidate)").fetchone()[0],
       'ambiguous_aliases_skipped':len(ambiguous), 'placebo_interventions_skipped':skipped_placebo,
       'base_database':str(base), 'base_database_sha256':hashlib.sha256(base.read_bytes()).hexdigest(),
       'retrieval_utc':manifest['retrieved_utc'], 'as_of_study_start':'2026-12-29',
       'meaning':'Exact intervention-name candidates only; clinical phase does not verify identity, target, role, or first entry.'}
    if db.execute('pragma integrity_check').fetchone()[0] != 'ok': raise ValueError('Candidate database integrity check failed')
    db.close();(out/f'candidate-summary{suffix}.json').write_text(json.dumps(metrics,indent=2)+'\n',encoding='utf8')
    print(json.dumps(metrics,indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,default=OUT)
    parser.add_argument('--db',type=Path,default=BASE);parser.add_argument('--candidate-suffix',default='');args=parser.parse_args()
    build_candidates(args.out,collect(args.out),args.db,args.candidate_suffix)
