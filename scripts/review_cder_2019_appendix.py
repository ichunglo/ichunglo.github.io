"""Reconcile 2019 CDER events with FDA's 48-row annual report appendix."""
import argparse
import csv
import datetime as dt
import json
import unicodedata
from pathlib import Path


def norm(s): return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True)
    p.add_argument('--appendix',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--report',type=Path,required=True);a=p.parse_args()
    if a.out.exists() or a.report.exists():raise FileExistsError('Choose new output paths')
    doc=json.loads(a.appendix.read_text(encoding='utf8')); source=doc['source_url']
    if source!='https://www.fda.gov/media/133911/download' or len(doc['rows'])!=48:raise ValueError('Unexpected appendix')
    with a.input.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f); fields=rd.fieldnames; original=list(rd)
    existing={norm(r['product_name']):r for r in original if r['center']=='CDER' and r['approval_date'].startswith('2019')}
    if len(existing)!=26:raise ValueError('Unexpected existing 2019 inventory')
    reviewed={}; new=[]
    for idx,(date,name,ingredient,indication,form) in enumerate(doc['rows'],1):
        name=name or ingredient
        date=dt.datetime.strptime(date,'%m/%d/%y').date().isoformat()
        k=norm(name)
        if k in reviewed:raise ValueError('Duplicate product '+name)
        prior=existing.get(k)
        if prior and (norm(prior['active_ingredient'])!=norm(ingredient) or prior['approval_date']!=date or norm(prior['indication'])!=norm(indication)):
            raise ValueError('Appendix mismatch for '+name)
        row=prior.copy() if prior else dict.fromkeys(fields,'')
        row.update(event_id=prior['event_id'] if prior else f'CDER-2019-{idx:03d}',center='CDER',scope_category='novel_drug',
            product_name=name,active_ingredient=ingredient,approval_date=date,indication=indication,
            source_url=source+('#page=25' if idx<=26 else '#page=26'),retrieval_date='2026-12-29',
            review_status='verified',include_in_annual='yes',exclusion_reason='',
            notes='Checked against FDA annual report appendix: product, ingredient, date and summarized use. Not current marketing status or label-level review.')
        reviewed[k]=row
    if set(existing)-set(reviewed):raise ValueError('Existing products absent from FDA appendix')
    for row in original:
        if row['center']=='CDER' and row['approval_date'].startswith('2019'):
            new.append(reviewed.pop(norm(row['product_name'])))
        else:new.append(row)
    new.extend(reviewed.values())
    if len({r['event_id'] for r in new})!=len({r['event_id'] for r in original})+22:
        raise ValueError('Unexpected event identity count')
    with a.out.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(new)
    a.report.write_text(json.dumps({'source':source,'scope':'FDA 2019 appendix, source-level review, not full labels or current status',
        'appendix_records':48,'existing_confirmed':26,'new_products':22,'mismatches':[]},indent=2)+'\n',encoding='utf8')
    print('2019 FDA appendix: 26 prior rows verified, 22 newly added; 48 total.')
if __name__=='__main__':main()
