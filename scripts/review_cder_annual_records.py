"""Compare transcribed CDER events against independently retrieved FDA list rows.

Only exact matches on product, ingredient, date and FDA's summarized use are
promoted. An annual-list verification is not a label-level review or evidence
that the product remains marketed. Source rows remain separately auditable.
"""
import argparse
import csv
import datetime as dt
import json
import re
import unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize('NFKC', s).casefold()
    s = re.sub(r'【\d+†([^†】]+)(?:†[^】]+)?】', r'\1', s)
    return re.sub(r'\s+', ' ', s).strip()


def parse(row):
    parts = [norm(x) for x in row.split('|')]
    if len(parts) < 5:
        raise ValueError('Incomplete FDA table row: ' + row)
    number, name, ingredient, date, indication = parts[:5]
    fmt = '%m/%d/%y' if re.search(r'/\d{2}$', date) else '%m/%d/%Y'
    return name, ingredient, dt.datetime.strptime(date, fmt).date().isoformat(), indication


def run(root, source, out, report):
    expected = {}
    for year in range(2021, 2026):
        doc = json.loads((root / f'fda-cder-{year}-review-extract.json').read_text(encoding='utf8'))
        if doc['year'] != year or not doc['url'].startswith('https://www.fda.gov/'):
            raise ValueError('Invalid FDA source')
        for text in doc['rows']:
            name, ingredient, date, indication = parse(text)
            key = (year, name)
            if key in expected:
                raise ValueError('Duplicate FDA product: ' + repr(key))
            expected[key] = (ingredient, date, indication, doc['url'])
    with source.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    mismatches, verified = [], set()
    for row in rows:
        if row['center'] != 'CDER' or row['approval_date'][:4] not in map(str, range(2021, 2026)):
            continue
        key = (int(row['approval_date'][:4]), norm(row['product_name']))
        ref = expected.get(key)
        if not ref:
            mismatches.append({'product': row['product_name'], 'reason': 'not found in FDA list'})
            continue
        ingredient, date, indication, url = ref
        failures = [k for k, a, b in [('ingredient', norm(row['active_ingredient']), ingredient),
                    ('date', row['approval_date'], date), ('indication', norm(row['indication']), indication)] if a != b]
        if failures:
            mismatches.append({'product': row['product_name'], 'fields': failures})
            continue
        row['review_status'], row['include_in_annual'] = 'verified', 'yes'
        row['notes'] = 'FDA annual-list transcription checked against a separately retrieved list: product, ingredient, date and summarized use match. This is not label-level or current marketing-status verification.'
        verified.add(key)
    report.write_text(json.dumps({'scope': 'FDA annual-list transcription, not prescribing label or current marketing status',
        'fda_rows': len(expected), 'matched_products': len(verified), 'mismatches': mismatches,
        'missing_products': sorted(str(k) for k in set(expected) - verified)}, indent=2)+'\n', encoding='utf8')
    if out.exists():
        raise FileExistsError(out)
    with out.open('w', encoding='utf8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    print(f'{len(verified)} products verified; {len(mismatches)} source-row mismatches; {len(expected)-len(verified)} missing or mismatched.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--root', type=Path, required=True)
    p.add_argument('--input', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True); a = p.parse_args()
    run(a.root, a.input, a.out, a.report)
