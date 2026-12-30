"""Create FDA importer inputs from the documented curation files in this folder."""
import csv
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AS_OF = '2026-12-29'
FIELDS = ('event_id','center','scope_category','product_name','active_ingredient',
          'application_number','approval_date','indication','patient_population',
          'source_url','retrieval_date','review_status','include_in_annual',
          'exclusion_reason','notes')
COVFIELDS = ('year','center','coverage_status','as_of','source_url','notes')

def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))

def csvout(name, fields, records):
    with (ROOT / name).open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(records)

events = []
for year in (2019, 2021, 2022, 2023, 2024, 2025, 2026):
    filename = 'cder-products-2019-partial.json' if year == 2019 else f'cder-products-{year}.json'
    for r in read(filename):
        dt = r['approval_date']
        parsed = datetime.strptime(dt, '%m/%d/%y' if len(dt.split('/')[-1]) == 2 else '%m/%d/%Y').date().isoformat()
        assert parsed[:4] == str(year)
        is_2026 = year == 2026
        events.append(dict(event_id=f'CDER-{year}-{r["number"]:03d}', center='CDER',
            scope_category='novel_drug', product_name=r['name'] or r['active_ingredient'], active_ingredient=r['active_ingredient'],
            application_number='', approval_date=parsed, indication=r['indication'], patient_population='',
            source_url=r['source_url'], retrieval_date=AS_OF,
            review_status='verified' if is_2026 else 'pending',
            include_in_annual='yes' if is_2026 else 'pending', exclusion_reason='',
            notes=('FDA listed no trade name; active ingredient used as product identifier. ' if not r['name'] else '') + 'FDA annual-list record; year and date checked. ' +
              ('Product-specific label review remains outstanding.' if is_2026 else
               'Automated transcription awaiting record-level review.')))

for r in read('cber-products-2026.json'):
    event_id = f'CBER-{r["application_number"]}-2026'
    core = dict(event_id=event_id, center='CBER', scope_category='cell_gene_therapy',
        product_name=r['product'], active_ingredient=r['active_ingredient'],
        application_number=r['application_number'], approval_date=r['approval_date'],
        indication=r['indication'], patient_population='', retrieval_date=AS_OF,
        review_status='verified', include_in_annual='yes', exclusion_reason='')
    for url in (r['product_page_url'], r['approval_letter_url']):
        if url:
            events.append(dict(core, source_url=url, notes=r['notes']))

for r in read('cber-products-2023-2025-partial.json'):
    core = dict(event_id=f'CBER-{r["application_number"]}-{r["year"]}', center='CBER',
        scope_category='cell_gene_therapy', product_name=r['product'], active_ingredient=r['active_ingredient'],
        application_number=r['application_number'], approval_date=r['approval_date'],
        indication='', patient_population='', retrieval_date=AS_OF,
        review_status='pending', include_in_annual='pending', exclusion_reason='')
    for url in (r['product_page_url'],r['annual_list_url']):
        events.append(dict(core,source_url=url,notes=r['notes'] or 'Source record identified; individual eligibility review remains outstanding.'))

for r in read('cber-products-2015-2022-partial.json'):
    core = dict(event_id=f'CBER-{r["application_number"]}-{r["year"]}', center='CBER',
        scope_category='cell_gene_therapy', product_name=r['product'], active_ingredient=r['active_ingredient'],
        application_number=r['application_number'], approval_date=r['approval_date'],
        indication='', patient_population='', retrieval_date=AS_OF,
        review_status='pending', include_in_annual='pending', exclusion_reason='')
    for url in dict.fromkeys((r['product_page_url'],r['approval_evidence_url'])):
        events.append(dict(core,source_url=url,notes=r['notes'] or 'Source record identified; individual eligibility review remains outstanding.'))

coverage = []
for row in read('annual-summary.json'):
    y = row['year']
    coverage.append(dict(year=y,center='CDER',coverage_status='partial',as_of=AS_OF,
        source_url=row['cder_source_url'], notes=('FDA annual count exists; product-level enumeration is incomplete.' if y < 2021 else
        'FDA annual list transcribed; cross-check against compilation and individual event review remain outstanding.')))
    if y >= 2023:
        coverage.append(dict(year=y,center='CBER',coverage_status='partial',as_of=AS_OF,
            source_url=f'https://www.fda.gov/vaccines-blood-biologics/development-approval-process-cber/{y}-biological-license-application-approvals',
            notes='FDA product search and inclusion review incomplete; annual total must remain null.'))
    elif y in (2015,2017,2019,2020,2021,2022):
        coverage.append(dict(year=y,center='CBER',coverage_status='partial',as_of=AS_OF,
            source_url='https://www.fda.gov/vaccines-blood-biologics/cellular-gene-therapy-products/approved-cellular-and-gene-therapy-products',
            notes='FDA product search and inclusion review incomplete; annual total must remain null.'))
    else:
        coverage.append(dict(year=y,center='CBER',coverage_status='not_reviewed',as_of='',source_url='',notes='No exhaustive product-level review yet.'))

csvout('curated-events.csv', FIELDS, events)
csvout('curated-coverage.csv', COVFIELDS, coverage)
print(f'Wrote {len(events)} source observations across {len({r["event_id"] for r in events})} product events and {len(coverage)} coverage rows.')
