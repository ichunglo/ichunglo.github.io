"""Add MACI's FDA-documented 2016 original approval as a product event."""
import argparse
import csv
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    with a.input.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f);fields=rd.fieldnames; rows=list(rd)
    if any(x['event_id']=='CBER-125603-2016' for x in rows):raise ValueError('MACI already present')
    row=dict.fromkeys(fields,'')
    row.update(event_id='CBER-125603-2016',center='CBER',scope_category='cell_gene_therapy',
        product_name='MACI',active_ingredient='autologous cultured chondrocytes on porcine collagen membrane',
        application_number='125603',approval_date='2016-12-13',
        indication='Repair of symptomatic full-thickness knee cartilage defects in adults.',
        patient_population='Adults',retrieval_date='2026-12-29',review_status='verified',include_in_annual='yes',
        notes='Original approval date and identity: FDA Purple Book. FDA product page describes the use; original label not separately reviewed. CBER annual coverage remains partial.')
    for u in ['https://purplebooksearch.fda.gov/index.cfm?blaNo=125603&event=productdetails',
              'https://www.fda.gov/vaccines-blood-biologics/cellular-gene-therapy-products/maci-autologous-cultured-chondrocytes-porcine-collagen-membrane']:
        rows.append(dict(row,source_url=u))
    with a.out.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print('Added MACI as one source-backed event with two FDA source observations.')
if __name__=='__main__':main()
