"""Build a per-visible-drug FDA coverage checkpoint from reviewed screens."""
import csv,json,hashlib,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'data/unified-landscape'
def read_csv(path):
 with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def main():
 data=json.loads((ROOT/'data/generated/unified-drug-target-landscape-2015-2026.json').read_text(encoding='utf8'))
 next_by={x['drug_key']:x for x in read_csv(D/'fda-next-decisions.csv')}
 pending={x['drug_key']:x for x in read_csv(D/'fda-pending-next-decisions.csv')}
 bio={x['drug_key']:x for x in read_csv(D/'fda-biologics-next-evidence.csv') if x['disposition'].startswith('hold')}
 out=[]
 for d in data['drugs']:
  if not d['website_included']:continue
  key=d['key'];detail='';evidence=''
  if d['has_fda']:
   status='FDA approval recorded'; evidence=(d.get('fda_evidence') or [{}])[0].get('url','')
  elif key in bio:
   status='product identity or scope lead held';detail=bio[key]['qualification'];evidence=bio[key]['approval_source_url']
  elif key in pending and pending[key]['next_status'] in ('verified_prodrug_relationship','unresolved','rejected_prefix'):
   q=pending[key];status='product identity or scope lead held' if q['next_status']!='rejected_prefix' else 'candidate rejected; no FDA match established'
   detail=q['relationship_note'];evidence=q['fda_application_url']
  elif key in next_by and next_by[key]['decision']=='hold':
   q=next_by[key];status='product identity or scope lead held';detail=q['reason'];evidence=q['fda_url']
  elif key in next_by and next_by[key]['decision']=='no_lead':
   status='no candidate in screened Drugs@FDA snapshot';detail='Name and alias screen of the available snapshot found no lead; this does not establish nonapproval.'
  else:
   status='FDA match not established';detail='No accepted FDA product match in the current dataset.'
  out.append({'drug_key':key,'name':d['name'],'target':d['target']['gene'] or d['target']['name'],
              'fda_coverage':status,'first_fda_year':d.get('first_fda_year') or '',
              'source_url':evidence,'review_note':detail})
 path=D/'fda-visible-coverage-20261231.csv'
 with path.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
 counts=dict(collections.Counter(x['fda_coverage'] for x in out))
 summary={'date':'2026-12-31','counts':counts,'input_dataset_sha256_lf':hashlib.sha256((ROOT/'data/generated/unified-drug-target-landscape-2015-2026.json').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
          'limitations':'Screened Drugs@FDA snapshot is incomplete and name-based; a missing match is not evidence of nonapproval. Some biologics, aliases, historic records and combination products require separate review.'}
 (D/'fda-visible-coverage-20261231.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
 print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
