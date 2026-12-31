"""Screen historical aliases against ChEMBL identities already in the unified cohort.

A unique alias and agreeing target make a traceable candidate, not proof of
identity or clinical activity. Does not introduce drugs or change targets.
"""
import argparse, collections, csv, json
from pathlib import Path
import duckdb
from clinical_arm_filter import norm
from build_unified_landscape import CORRECTIONS, UNCLEAR
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--molecules',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.output.exists():raise FileExistsError(a.output)
 history=json.loads((ROOT/'data/generated/audited-landscape-fda2026.json').read_text(encoding='utf8'))
 dataset=json.loads((ROOT/'data/generated/opentargets-single-agent-2026.json').read_text(encoding='utf8'))
 dataset['drugs'].extend(json.loads((ROOT/'data/unified-landscape/historical-enrichment.json').read_text(encoding='utf8'))['drugs'])
 hnames=collections.Counter(x['name'].strip().casefold() for x in history['drugs'])
 dnames=collections.Counter(x['key'] for x in dataset['drugs'])
 for drug in dataset['drugs']:
  key=drug['key']
  if key in CORRECTIONS:drug['target']={'gene':CORRECTIONS[key][0]}
  if key in UNCLEAR:drug['target']={'gene':''}
 aliases=collections.defaultdict(set)
 for did,name,synonyms,brands in duckdb.connect().execute('select id,name,synonyms,tradeNames from read_parquet(?)',[str(a.molecules)]).fetchall():
  for text in [name]+[x.get('label','') for x in (synonyms or []) if x.get('source')=='ChEMBL']+[x.get('label','') for x in (brands or [])]:
   n=norm(text)
   if len(n)>=5:aliases[n].add(did)
 id_to_drug={sid:d for d in dataset['drugs'] for sid in d['source_ids']}
 target={x['id']:x for x in history['targets']};links=collections.defaultdict(list)
 for x in history['links']:links[x['d']].append(x)
 output=[]
 for h in history['drugs']:
  ids=aliases.get(norm(h['name']),set()); candidates=[id_to_drug[x] for x in ids if x in id_to_drug]
  status='no unique ChEMBL alias'; drug=None; concordant=[]
  if len(ids)==1 and len(candidates)==1:
   drug=candidates[0];genes={v.strip().upper() for v in (drug['target'].get('gene') or '').split('|') if v.strip()}
   concordant=[target[x['t']].get('gene','') for x in links[h['id']] if (target[x['t']].get('gene') or '').strip().upper() in genes]
   if drug.get('_historical_id')==h['id'] or (h['name'].strip().casefold()==drug['key'] and hnames[drug['key']]==1 and dnames[drug['key']]==1):status='already cross-referenced'
   elif not genes:status='target unclear; held'
   elif not concordant:status='target does not agree; held'
   else:status='unique ChEMBL alias and concordant target; candidate'
  output.append({'historical_id':h['id'],'historical_name':h['name'],'chembl_ids':'|'.join(sorted(ids)),
    'drug_key':drug['key'] if drug else '', 'selected_target':drug['target'].get('gene','') if drug else '',
    'concordant_historical_genes':'|'.join(sorted(set(concordant))), 'decision':status})
 a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(output[0]));w.writeheader();w.writerows(output)
 print(dict(collections.Counter(x['decision'] for x in output)))
if __name__=='__main__':main()
