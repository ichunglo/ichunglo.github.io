#!/usr/bin/env python3
"""Build a separate, traceable FDA product-approval layer from curated CSVs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from collections import defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

START, END = 2015, 2026
EVENT_FIELDS = ('event_id','center','scope_category','product_name','active_ingredient',
    'application_number','approval_date','indication','patient_population','source_url',
    'retrieval_date','review_status','include_in_annual','exclusion_reason','notes')
COVERAGE_FIELDS = ('year','center','coverage_status','as_of','source_url','notes')
COVERAGE_RECONCILIATION_FIELDS = ('reconciled_count','reconciliation_source_url','reconciliation_notes')
MATCH_FIELDS = ('event_id','drug_id','match_status','identity_basis','source_url','notes')

def rows(path, fields, optional_fields=()):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        missing = set(fields) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f'{path}: missing columns: {sorted(missing)}')
        return [{k: (r.get(k) or '').strip() for k in (*fields,*optional_fields)} for r in reader]

def day(s, context):
    try:
        d = date.fromisoformat(s)
        if d.isoformat() != s:
            raise ValueError()
        return d
    except ValueError:
        raise ValueError(f'{context}: expected YYYY-MM-DD, got {s!r}') from None

def fda_url(url, context):
    p = urlparse(url)
    h = (p.hostname or '').lower()
    if (p.scheme != 'https' or not (h == 'fda.gov' or h.endswith('.fda.gov'))
            or p.username is not None or p.password is not None or p.port not in (None,443)
            or p.path in ('','/')):
        raise ValueError(f'{context}: an HTTPS FDA source URL is required')
    return url

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())

def application_key(value, context, counted=False):
    """Canonicalize NDA/BLA/STN numbers and an optional original supplement /0.

    Keep application and supplement separate; never turn an unrecognized string
    into an unvalidated key. Similar-looking numeric NDA and BLA IDs in the same
    center intentionally collide and require human reconciliation.
    """
    if not value:
        return None
    m = re.fullmatch(r'\s*(?:(?:NDA|BLA|STN)\s*[-:#]?\s*)?([0-9][0-9\s-]{0,12})(?:\s*/\s*(\d{1,3}))?\s*', value, re.I)
    if not m:
        raise ValueError(f'{context}: unsupported FDA application format {value!r}')
    digits = re.sub(r'[\s-]', '', m.group(1))
    if len(digits) > 6 or int(digits) == 0:
        raise ValueError(f'{context}: invalid FDA application number {value!r}')
    if counted and m.group(2) is not None and int(m.group(2)) != 0:
        raise ValueError(f'{context}: supplement is not an original approval; review event')
    return str(int(digits)).zfill(6)

def substantive(value):
    return bool(value and value.strip().lower() not in {
        'unknown','unclear','not known','not available','not reported','none',
        'n/a','na','n.a.','null','tbd','pending','unspecified','-', 'n/k'})

def build(events_file, coverage_file, as_of, mappings_file=None, baseline=None):
    cutoff = day(as_of, 'as_of')
    evrows = rows(events_file, EVENT_FIELDS)
    covrows = rows(coverage_file, COVERAGE_FIELDS, COVERAGE_RECONCILIATION_FIELDS)
    matches = rows(mappings_file, MATCH_FIELDS) if mappings_file else []
    events, observations, sources = {}, [], set()
    app_ids, product_keys = {}, {}
    for i, r in enumerate(evrows, 2):
        ctx = f'{events_file}:{i}'
        for key in ('event_id','center','scope_category','product_name','approval_date','source_url','retrieval_date','review_status','include_in_annual'):
            if not r[key]:
                raise ValueError(f'{ctx}: {key} is required')
        if not re.fullmatch(r'[A-Za-z0-9._:-]+', r['event_id']):
            raise ValueError(f'{ctx}: event_id contains unsupported characters')
        if r['center'] not in ('CDER','CBER'):
            raise ValueError(f'{ctx}: invalid center')
        expected = {'CDER':'novel_drug','CBER':'cell_gene_therapy'}[r['center']]
        if r['scope_category'] != expected:
            raise ValueError(f'{ctx}: category does not match center')
        approved = day(r['approval_date'], ctx)
        retrieved = day(r['retrieval_date'], ctx)
        if not START <= approved.year <= END or approved > cutoff or retrieved > cutoff:
            raise ValueError(f'{ctx}: approval/retrieval outside declared cutoff or scope')
        if retrieved < approved:
            raise ValueError(f'{ctx}: retrieval predates approval')
        fda_url(r['source_url'], ctx)
        if r['review_status'] not in ('verified','pending','excluded'):
            raise ValueError(f'{ctx}: invalid review_status')
        if r['include_in_annual'] not in ('yes','no','pending'):
            raise ValueError(f'{ctx}: invalid include_in_annual')
        if r['include_in_annual'] == 'yes' and r['review_status'] != 'verified':
            raise ValueError(f'{ctx}: counted records require verified review')
        if r['include_in_annual'] == 'yes':
            for field in ('active_ingredient','indication'):
                if not substantive(r[field]):
                    raise ValueError(f'{ctx}: counted record requires evidence-backed {field}')
            # FDA's numbered annual CDER list identifies each novel product,
            # date, ingredient and use but does not itself contain NDA/BLA IDs.
            # Preserve the missing application; do not invent one.
            annual_list = (r['center']=='CDER' and r['source_url']==
                f'https://www.fda.gov/drugs/novel-drug-approvals-fda/novel-drug-approvals-{approved.year}')
            # FDA's 2019 annual report appendix is its numbered source for
            # original product, ingredient, date and summarized use.
            annual_list = annual_list or (r['center']=='CDER' and approved.year==2019 and r['source_url'] in {
                'https://www.fda.gov/media/133911/download#page=25',
                'https://www.fda.gov/media/133911/download#page=26'})
            if not substantive(r['application_number']) and not annual_list:
                raise ValueError(f'{ctx}: counted record requires application_number or the official CDER annual list')
        if r['review_status'] == 'excluded' and (r['include_in_annual'] != 'no' or not r['exclusion_reason']):
            raise ValueError(f'{ctx}: exclusions require a reason and include_in_annual=no')
        core = {k:r[k] for k in EVENT_FIELDS if k not in ('source_url','retrieval_date','notes')}
        previous = events.get(r['event_id'])
        if previous and previous != core:
            raise ValueError(f'{ctx}: conflicting records for {r["event_id"]}')
        events[r['event_id']] = core
        app = application_key(r['application_number'], ctx, r['include_in_annual']=='yes')
        if app:
            k = (r['center'], app)
            if k in app_ids and app_ids[k] != r['event_id']:
                raise ValueError(f'{ctx}: duplicate application {r["application_number"]}; reconcile product events')
            app_ids[k] = r['event_id']
        k = (r['center'], norm(r['product_name']), r['approval_date'])
        if k in product_keys and product_keys[k] != r['event_id']:
            raise ValueError(f'{ctx}: duplicate product/date; reconcile aliases')
        product_keys[k] = r['event_id']
        observations.append((r['event_id'],r['source_url'],r['retrieval_date'],r['notes']))
        sources.add(r['source_url'])
    cov = {}
    for i, r in enumerate(covrows, 2):
        ctx = f'{coverage_file}:{i}'
        try: year = int(r['year'])
        except ValueError: raise ValueError(f'{ctx}: invalid year') from None
        if not START <= year <= END or r['center'] not in ('CDER','CBER'):
            raise ValueError(f'{ctx}: invalid year or center')
        if r['coverage_status'] not in ('complete','partial','not_reviewed'):
            raise ValueError(f'{ctx}: invalid coverage status')
        if r['coverage_status'] != 'not_reviewed':
            fda_url(r['source_url'], ctx)
            coverage_date=day(r['as_of'],ctx)
            if coverage_date > cutoff or coverage_date.year < year:
                raise ValueError(f'{ctx}: coverage date is outside the year/cutoff')
            sources.add(r['source_url'])
        if (year,r['center']) in cov: raise ValueError(f'{ctx}: duplicate coverage row')
        cov[(year,r['center'])] = r
    for event in events.values():
        year=int(event['approval_date'][:4]); rec=cov.get((year,event['center']))
        if rec and rec['coverage_status']=='complete' and (event['include_in_annual']=='pending' or event['review_status']=='pending'):
            raise ValueError(f'{year} {event["center"]}: complete coverage has pending eligibility')
        if rec and rec['coverage_status']=='complete' and event['approval_date'] > rec['as_of']:
            raise ValueError(f'{year} {event["center"]}: event later than coverage review date')
    valid_ids = None
    if baseline:
        from urllib.parse import quote
        with closing(sqlite3.connect('file:'+quote(str(Path(baseline).resolve()).replace('\\','/'),safe='/:')+'?mode=ro',uri=True)) as db:
            valid_ids={r[0] for r in db.execute('SELECT drug_id FROM drugs')}
    seen=set()
    for i, r in enumerate(matches, 2):
        ctx=f'{mappings_file}:{i}'
        if r['event_id'] not in events or not r['drug_id'] or r['match_status'] not in ('verified','candidate','rejected'):
            raise ValueError(f'{ctx}: invalid event, drug or match_status')
        if valid_ids is not None and r['drug_id'] not in valid_ids:
            raise ValueError(f'{ctx}: drug ID missing from baseline')
        if r['match_status']=='verified':
            if valid_ids is None: raise ValueError(f'{ctx}: verified match requires --baseline for drug ID validation')
            if not r['identity_basis']: raise ValueError(f'{ctx}: verified match requires identity evidence')
            fda_url(r['source_url'],ctx)
            sources.add(r['source_url'])
        pair=(r['event_id'],r['drug_id'])
        if pair in seen: raise ValueError(f'{ctx}: duplicate mapping')
        seen.add(pair)
    counts=defaultdict(int)
    for event in events.values():
        if event['include_in_annual']=='yes': counts[(int(event['approval_date'][:4]),event['center'])] += 1
    for (year,center),r in cov.items():
        if r['coverage_status'] != 'complete':
            continue
        expected=r['reconciled_count']
        ctx=f'{year} {center}'
        if not re.fullmatch(r'0|[1-9][0-9]*',expected):
            raise ValueError(f'{ctx}: complete coverage requires a non-negative reconciled_count')
        fda_url(r['reconciliation_source_url'],ctx)
        if int(expected) != counts[(year,center)]:
            raise ValueError(f'{ctx}: reconciled_count differs from distinct counted events')
        if not substantive(r['reconciliation_notes']):
            raise ValueError(f'{ctx}: complete coverage requires reconciliation notes')
        if int(expected)==0:
            first=urlparse(r['source_url']); second=urlparse(r['reconciliation_source_url'])
            if ((first.hostname or '').lower(),first.path.rstrip('/')) == ((second.hostname or '').lower(),second.path.rstrip('/')):
                raise ValueError(f'{ctx}: zero requires an additional distinct FDA source')
            if len(r['reconciliation_notes'].strip()) < 30:
                raise ValueError(f'{ctx}: zero requires a substantive review of scope and sources')
        sources.add(r['reconciliation_source_url'])
    annual=[]
    for year in range(START,END+1):
        statuses={c:cov.get((year,c),{}).get('coverage_status','not_reviewed') for c in ('CDER','CBER')}
        values={c:counts[(year,c)] if statuses[c]=='complete' else None for c in ('CDER','CBER')}
        annual.append({'year':year,'cder_count':values['CDER'],'cber_count':values['CBER'],
          'total_count':sum(values.values()) if all(v is not None for v in values.values()) else None,
          'cder_coverage':statuses['CDER'],'cber_coverage':statuses['CBER'],
          'cder_as_of':cov.get((year,'CDER'),{}).get('as_of') or None,
          'cber_as_of':cov.get((year,'CBER'),{}).get('as_of') or None})
    payload={'as_of':as_of,'scope':'CDER novel drug approvals and eligible CBER cell and gene therapy product approvals; count original qualifying product events.',
        'source_urls':sorted(sources),'years':annual,
        'limitations':['Incomplete coverage is null, not zero.','Approval events are products, not all approved drugs or target approvals.',
        'FDA approval does not establish that every target associated with a drug mediates an approved use.']}
    return events,observations,cov,matches,payload

def write_output(out, result, inputs):
    events, observations, cov, matches, payload = result
    out.mkdir(parents=True,exist_ok=True)
    targets=[out/'fda_2026_annual.json',out/'fda_2026_layer.sqlite',out/'fda_2026_manifest.json']
    if any(p.exists() for p in targets):
        raise FileExistsError('Refusing to overwrite output; choose a new --output-dir')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        dbpath=Path(tmp)/'fda_2026_layer.sqlite'
        with closing(sqlite3.connect(dbpath)) as db, db:
            db.executescript('''PRAGMA foreign_keys=ON;
              CREATE TABLE fda_product_event(event_id TEXT PRIMARY KEY,center TEXT NOT NULL,scope_category TEXT NOT NULL,product_name TEXT NOT NULL,active_ingredient TEXT,application_number TEXT,approval_date TEXT NOT NULL,indication TEXT,patient_population TEXT,review_status TEXT NOT NULL,include_in_annual TEXT NOT NULL,exclusion_reason TEXT);
              CREATE TABLE fda_event_source(event_id TEXT NOT NULL REFERENCES fda_product_event,source_url TEXT NOT NULL,retrieval_date TEXT NOT NULL,notes TEXT,PRIMARY KEY(event_id,source_url,retrieval_date));
              CREATE TABLE fda_coverage(year INTEGER NOT NULL,center TEXT NOT NULL,coverage_status TEXT NOT NULL,as_of TEXT,source_url TEXT,notes TEXT,reconciled_count TEXT,reconciliation_source_url TEXT,reconciliation_notes TEXT,PRIMARY KEY(year,center));
              CREATE TABLE fda_drug_crosswalk(event_id TEXT NOT NULL REFERENCES fda_product_event,drug_id TEXT NOT NULL,match_status TEXT NOT NULL,identity_basis TEXT,source_url TEXT,notes TEXT,PRIMARY KEY(event_id,drug_id));''')
            eventkeys=[k for k in EVENT_FIELDS if k not in ('source_url','retrieval_date','notes')]
            db.executemany('INSERT INTO fda_product_event VALUES ('+','.join('?'*len(eventkeys))+')',[[v[k] for k in eventkeys] for v in events.values()])
            db.executemany('INSERT INTO fda_event_source VALUES (?,?,?,?)', observations)
            db.executemany('INSERT INTO fda_coverage VALUES (?,?,?,?,?,?,?,?,?)',[(y,c,r['coverage_status'],r['as_of'],r['source_url'],r['notes'],r['reconciled_count'],r['reconciliation_source_url'],r['reconciliation_notes']) for (y,c),r in cov.items()])
            db.executemany('INSERT INTO fda_drug_crosswalk VALUES (?,?,?,?,?,?)',[[r[k] for k in MATCH_FIELDS] for r in matches])
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('SQLite integrity check failed')
        manifest={'as_of':payload['as_of'],'inputs':{str(p):digest(p) for p in inputs if p},
            'events':len(events),'source_observations':len(observations),'crosswalk_rows':len(matches),
            'year_center_coverage_rows':len(cov),'sqlite_sha256':digest(dbpath)}
        for name,obj in [('fda_2026_annual.json',payload),('fda_2026_manifest.json',manifest)]:
            (Path(tmp)/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        for target in targets:
            os.replace(Path(tmp)/target.name,target)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',required=True,help='curator event CSV')
    p.add_argument('--coverage',required=True,help='coverage review CSV')
    p.add_argument('--as-of',required=True,help='YYYY-MM-DD snapshot cutoff')
    p.add_argument('--crosswalk',help='optional reviewed event-to-drug mapping CSV')
    p.add_argument('--baseline',help='optional v6 SQLite for read-only drug ID validation')
    p.add_argument('--output-dir',default='data/fda-2026/generated')
    a=p.parse_args()
    result=build(a.events,a.coverage,a.as_of,a.crosswalk,a.baseline)
    write_output(Path(a.output_dir),result,[a.events,a.coverage,a.crosswalk,a.baseline])
    print(json.dumps({'events':len(result[0]),'output_dir':a.output_dir,'annual':result[4]['years']},indent=2))

if __name__=='__main__': main()
