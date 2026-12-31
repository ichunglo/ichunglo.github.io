"""Conservative, offline Drugs@FDA identity evidence for the unified snapshot."""
import argparse
import collections
import csv
import datetime as dt
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ZIP = ROOT.parent / 'Scientific_Blog-tmp-quarto-diagnostic/fda-drugsatfda-2026-11-02.zip'
DATA = ROOT / 'data/generated/unified-drug-target-landscape-2015-2026.json'
OUT = ROOT / 'data/unified-landscape'
SOURCE = 'https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files'

def normalize(value):
    return ' '.join((value or '').casefold().split())

def valid_single(value):
    # Retain all punctuation, suffixes and salts; do not split combinations.
    return bool(value and not re.search(r'[;,/]|\s(?:and|with|plus)\s', value, re.I))

def valid_date(value):
    value = value[:10]
    try:
        return dt.date.fromisoformat(value).isoformat() if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) else ''
    except ValueError:
        return ''

def table(z, name):
    with z.open(name) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding='cp1252', newline=''), delimiter='\t'))

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()

def build(drugs, apps, products, submissions):
    index = collections.defaultdict(list)
    for d in drugs:
        name = normalize(d.get('generic', ''))
        if valid_single(name): index[name].append(d)
    types = {a['ApplNo']: a['ApplType'].strip() for a in apps}
    orig = collections.defaultdict(list)
    for s in submissions:
        day = valid_date(s['SubmissionStatusDate'])
        if s['SubmissionType'].strip() == 'ORIG' and s['SubmissionStatus'].strip() == 'AP' and day:
            orig[s['ApplNo']].append((day, s['SubmissionNo'].strip()))
    matches = collections.defaultdict(list)
    for p in products:
        name = normalize(p['ActiveIngredient'])
        app = p['ApplNo']
        if not valid_single(name) or len(index.get(name, [])) != 1 or types.get(app) not in ('NDA', 'BLA') or not orig.get(app): continue
        d = index[name][0]
        for day, sub in orig[app]:
            matches[d['key']].append((day, types[app], app, sub, p))
    rows = []
    for d in drugs:
        records = matches.get(d['key'], [])
        if not records: continue
        earliest = min(x[0] for x in records)
        prior_year = d.get('first_fda_year')
        # Existing evidence can precede the FDA snapshot's exact-name evidence.
        conflict = isinstance(prior_year, int) and prior_year < int(earliest[:4])
        generic = normalize(d.get('generic',''))
        brands = {normalize(x) for x in [d.get('name',''), *d.get('brands',[])] if normalize(x) != generic and len(normalize(x)) >= 4}
        related = set()
        for product in products:
            app = product['ApplNo']
            ingredient = normalize(product['ActiveIngredient'])
            brand = normalize(product['DrugName'])
            if types.get(app) not in ('NDA','BLA') or not valid_single(ingredient): continue
            if not (ingredient.startswith(generic + ' ') or brand in brands): continue
            for day, sub in orig.get(app, []):
                if day < earliest:
                    related.add(f"{types[app]}{app}:{day}:{product['ActiveIngredient']}:{product['DrugName']}")
        in_window = '2015-01-01' <= earliest <= '2026-12-31'
        status = ('existing_earlier_date_review' if conflict else
                  'earliest_outside_window' if not in_window else
                  'earlier_related_record_review' if related and not d.get('has_fda_window') else
                  'already_in_window' if d.get('has_fda_window') else
                  'existing_fda_review' if d.get('has_fda') else 'new_candidate')
        for day, typ, app, sub, p in sorted(records, key=lambda x: (x[0], x[1], x[2], x[3], x[4]['ProductNo'])):
            if day != earliest: continue
            rows.append({'drug_key': d['key'], 'drug_generic': d.get('generic',''), 'drug_name': d.get('name',''),
              'source_ids': '|'.join(d.get('source_ids',[])), 'website_included': str(bool(d.get('website_included'))).lower(),
              'fda_ingredient': p['ActiveIngredient'], 'fda_product': p['DrugName'], 'application_type': typ,
              'application_number': app, 'product_number': p['ProductNo'], 'submission_type': 'ORIG',
              'submission_number': sub, 'approval_date': day, 'snapshot_first_exact_ingredient_date': earliest,
              'earlier_related_fda_records_for_review': ' | '.join(sorted(related)),
              'existing_first_fda_year': prior_year if prior_year is not None else '',
              'existing_has_fda': str(bool(d.get('has_fda'))).lower(), 'existing_has_fda_window': str(bool(d.get('has_fda_window'))).lower(),
              'status': status, 'identity_basis': 'unique exact generic to whole FDA active ingredient; case and whitespace only',
              'fda_url': f'https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={app}',
              'limitation': 'Name-based candidate; application approval is not necessarily first ingredient or indication approval; verify identity and current regulatory status.'})
    return rows

def build_events(drugs, events, snapshot_rows):
    index = collections.defaultdict(list)
    for d in drugs:
        name = normalize(d.get('generic',''))
        if valid_single(name): index[name].append(d)
    snapshot = collections.defaultdict(list)
    for r in snapshot_rows: snapshot[r['drug_key']].append(r)
    result = []
    for e in events:
        name = normalize(e.get('active_ingredient',''))
        day = valid_date(e.get('approval_date',''))
        if (e.get('review_status') != 'verified' or e.get('include_in_annual') != 'yes' or
            not ('2015-01-01' <= day <= '2026-12-31') or not valid_single(name) or len(index.get(name,[])) != 1): continue
        d = index[name][0]
        prior = d.get('first_fda_year')
        older = [r for r in snapshot.get(d['key'],[]) if r['approval_date'] < day]
        status = ('existing_earlier_date_review' if (isinstance(prior,int) and prior < int(day[:4])) or older else
                  'already_in_window' if d.get('has_fda_window') else
                  'existing_fda_review' if d.get('has_fda') else 'new_candidate')
        result.append({'drug_key':d['key'], 'drug_generic':d.get('generic',''), 'drug_name':d.get('name',''),
          'source_ids':'|'.join(d.get('source_ids',[])), 'website_included':str(bool(d.get('website_included'))).lower(),
          'event_id':e['event_id'], 'center':e['center'], 'fda_ingredient':e['active_ingredient'], 'fda_product':e['product_name'],
          'application_number':e['application_number'], 'approval_date':day, 'source_url':e['source_url'],
          'retrieval_date':e['retrieval_date'], 'source_review_status':e['review_status'],
          'existing_first_fda_year':prior if prior is not None else '', 'status':status,
          'earlier_exact_snapshot_applications':' | '.join(sorted({r['application_type']+r['application_number']+':'+r['approval_date'] for r in older})),
          'limitation':'Exact name candidate only; event date may not be first ingredient approval. Review original FDA source and any earlier applications.'})
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fda-zip', type=Path, default=DEFAULT_ZIP)
    parser.add_argument('--dataset', type=Path, default=DATA)
    args = parser.parse_args()
    with args.dataset.open(encoding='utf-8') as f: drugs = json.load(f)['drugs']
    with zipfile.ZipFile(args.fda_zip) as z:
        rows = build(drugs, table(z,'Applications.txt'), table(z,'Products.txt'), table(z,'Submissions.txt'))
    if not rows: raise SystemExit('No matches; no files written')
    event_path = ROOT / 'data/fda-2026-curation/curated-events-v2.csv'
    with event_path.open(encoding='utf-8-sig',newline='') as f: events = list(csv.DictReader(f))
    event_rows = build_events(drugs, events, rows)
    if event_rows:
        with (OUT / 'fda-bulk-events.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(event_rows[0])); w.writeheader(); w.writerows(event_rows)
    output = OUT / 'fda-bulk-evidence.csv'
    with output.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    unique = {r['drug_key']:r for r in rows}
    counts = collections.Counter(r['status'] for r in unique.values())
    new = [r for r in unique.values() if r['status']=='new_candidate']
    event_new = {r['drug_key']:r for r in event_rows if r['status']=='new_candidate'}
    report = f'''# FDA bulk match evidence\n\nOffline exact-name candidate screen. No dashboard or curated data was changed. Snapshot filename indicates 2026-11-02; the download time and completeness were not independently established. FDA source: {SOURCE}.\n\n- Unified dataset: `{args.dataset}`; SHA-256 `{digest(args.dataset)}`; {len(drugs)} drugs.\n- Drugs@FDA ZIP: `{args.fda_zip}`; SHA-256 `{digest(args.fda_zip)}`.\n- Reviewed event input: `{event_path}`; SHA-256 `{digest(event_path)}`. Verified and included events only; row-level source URLs and event identifiers are retained.
- Event evidence: `fda-bulk-events.csv`; {len(event_rows)} event rows, {len({r['drug_key'] for r in event_rows})} distinct drugs; status counts (event rows): {dict(sorted(collections.Counter(r['status'] for r in event_rows).items()))}.
- Evidence: `fda-bulk-evidence.csv`; {len(rows)} product/submission rows for {len(unique)} distinct dataset drug keys.\n- Distinct drugs by status: {dict(sorted(counts.items()))}.\n- New Drugs@FDA candidates: {len(new)} distinct drugs, {sum(r['website_included']=='true' for r in new)} currently website-included.
- New event candidates: {len(event_new)} distinct drugs, {sum(r['website_included']=='true' for r in event_new.values())} currently website-included. Repeated event IDs may represent distinct source citations. These are potential additions, not verified identities or a revised dashboard count.\n\nThe screen compares only the complete generic field with the complete FDA active ingredient after case and whitespace normalization. Duplicate dataset names, obvious combinations, aliases, brands, suffix removal and salt expansion are excluded. Only approved NDA/BLA original submissions with a valid date are considered; the earliest matching exact-ingredient date is selected across the entire snapshot, including dates before 2015. Existing earlier dataset years force review. Earlier FDA ingredient-prefix or exact brand hits are warnings only, never identity matches; they can identify a possible older salt or product and force review for new candidates. All same-day product and submission records are preserved. Status `earliest_outside_window` is supporting audit evidence, not a 2015–2026 match. Dates, application identifiers, product numbers, submission numbers and source links are retained.\n\nThis exact-name rule does not establish chemical identity or prove an ingredient's first FDA approval; salts, biologic suffixes, combinations, CBER-only products and data after the snapshot may be missed. Drugs@FDA original application dates do not establish indication-specific approvals, target mechanisms, current marketing status, or that an approval has not been withdrawn. No match does not mean no approval. Existing FDA evidence may use other aliases or sources; compare it before integration.\n\n## Integration after review\n\n1. Review each `new_candidate` in both evidence files against the FDA application and dataset source identifiers, including ingredient identity, all earlier applications and approval status. Resolve `existing_fda_review` and `existing_earlier_date_review` separately; never replace earlier evidence with a later date.\n2. For accepted records, preserve the full FDA application/submission/product provenance and the existing evidence. Integrate through a separately reviewed change to the unified data-building pipeline, recompute its earliest FDA year and window membership across all evidence, then regenerate counts and audit artifacts. Do not infer indication or target evidence from this file.\n3. Rebuild and validate the dashboard separately; this script neither edits nor publishes it. Reproduce with `python scripts/fda_bulk_match.py --fda-zip <local-snapshot.zip>` and test with `python scripts/fda_bulk_match_test.py`.\n'''
    (OUT / 'fda-bulk-report.md').write_text(report,encoding='utf-8')
    print(report)

if __name__ == '__main__': main()
