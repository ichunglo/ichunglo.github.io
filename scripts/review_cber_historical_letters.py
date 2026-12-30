"""Promote historical CBER product events supported by original FDA decisions.

This verifies an original product approval and broad original use, not the
current label or a complete inventory for any year.
"""
import argparse
import csv
import json
from pathlib import Path


def main():
    p = argparse.ArgumentParser(); p.add_argument('--input', type=Path, required=True)
    p.add_argument('--review', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    records = json.loads(a.review.read_text(encoding='utf8'))
    # Living manipulated cell/tissue products and therapeutic viral gene
    # products are within the chart's selected scope. Conventional cord blood
    # and acellular engineered tissues are not counted under that scope.
    selected = {r['product']: r for r in records if r['product'] in {
        'ADSTILADRIN','HEMGENIX','SKYSONA','ZYNTEGLO','CARVYKTI',
        'RETHYMIC','STRATAGRAFT','ABECMA','BREYANZI','TECARTUS',
        'ZOLGENSMA','LUXTURNA','YESCARTA','KYMRIAH','IMLYGIC'}}
    if len(selected) != 15: raise ValueError('Historical review inventory changed')
    with a.input.open(encoding='utf-8-sig', newline='') as f:
        rd=csv.DictReader(f); fields=rd.fieldnames; rows=list(rd)
    new=[]; seen=set(); sources=set()
    for row in rows:
        if row['center'] != 'CBER' or row['product_name'] not in selected:
            new.append(row); continue
        r=selected[row['product_name']]; seen.add(r['product'])
        if row['approval_date'] != r['approval_date'] or row['application_number'] != r['application_number']:
            raise ValueError('Identity/date disagreement: '+r['product'])
        # This old search references BEQVEZ's application, not CARVYKTI.
        if r['product']=='CARVYKTI' and 'query=125786' in row['source_url']:
            continue
        row.update(indication=r['original_indication_summary'], review_status='verified',
                   include_in_annual='yes', exclusion_reason='')
        row['notes']='Original FDA approval event and summarized use reviewed; original prescribing label has not been separately transcribed. Annual CBER inventory remains incomplete.'
        new.append(row); sources.add((row['event_id'],row['source_url']))
    if seen != set(selected): raise ValueError('Missing historical event: '+repr(set(selected)-seen))
    for product,r in selected.items():
        url=r['original_approval_letter_url']
        if product=='IMLYGIC':
            url='https://www.accessdata.fda.gov/scripts/opdlisting/oopd/detailedIndex.cfm?cfgridkey=334011'
        if not url.startswith('https://www.fda.gov/') and not url.startswith('https://www.accessdata.fda.gov/'):
            raise ValueError('Missing FDA decision source for '+product)
        template=next(x for x in new if x['center']=='CBER' and x['product_name']==product).copy()
        if (template['event_id'],url) not in sources:
            template['source_url']=url; template['retrieval_date']='2026-12-29'; new.append(template)
    if a.out.exists(): raise FileExistsError(a.out)
    with a.out.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(new)
    print(f'{len(selected)} historical CBER product approvals verified; no year marked complete.')


if __name__=='__main__': main()
