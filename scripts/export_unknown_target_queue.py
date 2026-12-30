"""Export the remaining unknown-target records without implying individual review."""
import argparse,csv,json
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--input-json',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 if a.out.exists():raise FileExistsError(a.out)
 data=json.loads(a.input_json.read_text(encoding='utf8'));rows=[]
 for d in data['drugs']:
  if d['target']['id']!='unclear':continue
  h=d.get('possible_target_records',[]);s=d.get('supplier_catalog_leads',[])
  rank=0 if h and s else 1 if h else 2 if s else 3
  rows.append({'priority':rank,'drug_key':d['key'],'generic':d['generic'],'display_name':d['name'],'source_ids':'|'.join(d['source_ids']),
   'trial_count':d['trial_count'],'fda_application_recorded':int(d['has_fda']),
   'historical_leads':len(h),'supplier_leads':len(s),'supplier_catalog_status':d.get('supplier_catalog_status','not recorded'),
   'supplier_product_urls':'|'.join(x['product_url'] for x in s),'review_outcome':'unknown target',
   'review_note':'Catalog screening is not an individual mechanism review.'})
 rows.sort(key=lambda x:(x['priority'],-x['trial_count'],x['drug_key']))
 a.out.parent.mkdir(parents=True,exist_ok=True)
 with a.out.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 print('Unknown-target records:',len(rows))
if __name__=='__main__':main()
