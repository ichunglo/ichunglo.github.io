"""Audit-only Drugs@FDA screen; outputs no changes to the unified dataset."""
import argparse, collections, concurrent.futures, csv, datetime, hashlib, io, json, re, urllib.parse, urllib.request, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/unified-landscape'
DATA=ROOT/'data/generated/unified-drug-target-landscape-2015-2026.json'
ZIP=ROOT.parent/'Scientific_Blog-tmp-quarto-diagnostic/fda-drugsatfda-2026-11-02.zip'
REVIEW={('fitusiran','NDA219019','fitusiran sodium'):('FDA label states fitusiran dose is equivalent to fitusiran sodium','https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/219019s000lbl.pdf'),('alendronic acid','NDA020560','alendronate sodium'):('FDA label explicitly states alendronate sodium is equivalent to alendronic acid','https://www.accessdata.fda.gov/drugsatfda_docs/nda/99/020560_S014_FOSAMAX%20TABLETS.pdf')}
SALT=re.compile(r' (?:hydrochloride|hydrobromide|sodium|potassium|calcium|acetate|mesylate|maleate|succinate|fumarate|phosphate|sulfate|tartrate|citrate|besylate|tosylate|oxalate|malate|chloride|sodium hydrate|disodium|dihydrochloride)$')
def norm(s): return ' '.join((s or '').casefold().split())
def single(s): return bool(s and not re.search(r'[;,/+] |[;,/+]|\s(?:and|with|plus)\s',s,re.I))
def root(s): return SALT.sub('',s)
def readtable(z,n):
 with z.open(n) as f:return list(csv.DictReader(io.TextIOWrapper(f,encoding='cp1252',newline=''),delimiter='\t'))
def date(s):
 try:return datetime.date.fromisoformat(s[:10]).isoformat()
 except (ValueError,TypeError):return ''
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fetch(app):
 url='https://api.fda.gov/drug/drugsfda.json?'+urllib.parse.urlencode({'search':'application_number:"'+app+'"','limit':1})
 try:
  with urllib.request.urlopen(url,timeout=25) as f:j=json.load(f)
  return url,j['results'][0],j.get('meta',{}).get('last_updated',''),''
 except Exception as e:return url,{},'',str(e)
def output(out_dir,name,rows,fields):
 with (out_dir/name).open('x',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',type=Path,default=DATA);ap.add_argument('--fda-zip',type=Path,default=ZIP);ap.add_argument('--out-dir',type=Path,required=True);a=ap.parse_args()
 a.out_dir.mkdir(parents=True,exist_ok=True)
 for name in ('fda-next-evidence.csv','fda-next-decisions.csv','fda-next-summary.json'):
  if (a.out_dir/name).exists():raise FileExistsError(a.out_dir/name)
 drugs=json.loads(a.dataset.read_text(encoding='utf8'))['drugs']; cohort={d['key']:d for d in drugs if d.get('website_included') and not d.get('has_fda')}; assert len({d['key'] for d in drugs})==len(drugs)
 names=collections.defaultdict(set); owners=collections.defaultdict(set); roots=collections.defaultdict(set)
 for d in drugs:
  for field,val in [('generic',d.get('generic','')),('name',d.get('name',''))]+[('brand',v) for v in d.get('brands',[])]:
   n=norm(val)
   if len(n)<4 or not single(n):continue
   owners[n].add(d['key']);roots[root(n)].add(d['key'])
   if d['key'] in cohort:names[n].add((d['key'],field))
 # Historical names linked by source identifiers are leads, not identity proof.
 alias_path=OUT/'historical-alias-screen.csv'
 by_id=collections.defaultdict(set)
 for d in drugs:
  for source_id in d.get('source_ids',[]):by_id[source_id].add(d['key'])
 with alias_path.open(encoding='utf8',newline='') as f:
  for row in csv.DictReader(f):
   n=norm(row.get('historical_name',''))
   ids=re.findall(r'CHEMBL[0-9]+',row.get('chembl_ids',''),re.I)
   keys=set().union(*(by_id.get(i.upper(),set()) for i in ids)) if ids else set()
   if len(n)>=4 and single(n) and len(keys)==1:
    key=next(iter(keys));owners[n].add(key);roots[root(n)].add(key)
    if key in cohort:names[n].add((key,'historical_alias'))
 # Build both directions of limited salt-root search; all such hits remain holds.
 salt_names=collections.defaultdict(set)
 for n,entries in names.items():
  if root(n)!=n:salt_names[root(n)].update(entries)
 # Reviewed FDA-specific mappings also seed FDA ingredient search.
 for key,app,ing in REVIEW:
  if key in cohort:names[ing].add((key,'reviewed_alias'))
 with zipfile.ZipFile(a.fda_zip) as z:apps=readtable(z,'Applications.txt');products=readtable(z,'Products.txt');subs=readtable(z,'Submissions.txt')
 types={x['ApplNo']:x['ApplType'].strip() for x in apps};orig=collections.defaultdict(set)
 for s in subs:
  day=date(s['SubmissionStatusDate']); app=s['ApplNo']
  if types.get(app) in ('NDA','BLA') and s['SubmissionType'].strip()=='ORIG' and s['SubmissionStatus'].strip()=='AP' and day:orig[app].add((day,s['SubmissionNo'].strip()))
 hits=[]
 for p in products:
  ing=norm(p['ActiveIngredient']); brand=norm(p['DrugName']);app=p['ApplNo']
  if app not in orig:continue
  found=collections.defaultdict(set)
  # Complete single-ingredient equality only. Mixtures remain leads, never matches.
  for key,field in names.get(ing,set()):found[key].add('ingredient_'+field)
  for key,field in names.get(brand,set()):found[key].add('product_'+field)
  if single(ing):
   for key,field in salt_names.get(root(ing),set()):found[key].add('salt_variant_'+field)
   r=root(ing)
   if r!=ing:
    for key,field in names.get(r,set()):found[key].add('salt_prefix_'+field)
  # Capture exact individual components of FDA mixtures as holds.
  if not single(ing):
   for part in re.split(r'\s*[,;/+]\s*|\s+(?:and|with|plus)\s+',ing):
    for key,field in names.get(part,set()):found[key].add('mixture_component_'+field)
  for key,methods in found.items():
   d=cohort[key]; collisions=sorted((owners.get(ing,set())|roots.get(root(ing),set()))-{key}) if single(ing) else []
   for day,sub in orig[app]:hits.append(dict(drug_key=key,generic=d.get('generic',''),name=d.get('name',''),source_ids='|'.join(d.get('source_ids',[])),methods='|'.join(sorted(methods)),fda_ingredient=p['ActiveIngredient'],fda_product=p['DrugName'],application=types[app]+app,product_number=p['ProductNo'].strip(),submission_number=sub,approval_date=day,duplicate_identity_keys='|'.join(collisions),fda_url='https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo='+app))
 # Verify all potentially eligible complete generic identities in the FDA API.
 possible=[x for x in hits if single(norm(x['fda_ingredient'])) and not x['duplicate_identity_keys'] and (('ingredient_generic' in x['methods'].split('|') and len(owners[norm(x['fda_ingredient'])])==1) or (x['drug_key'],x['application'],norm(x['fda_ingredient'])) in REVIEW)]
 applications=sorted({x['application'] for x in possible})
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool: checks=dict(zip(applications,pool.map(fetch,applications)))
 for x in hits:
  x.update(decision='hold',reason='alias, salt, brand, mixture or duplicate identity requires review',identity_url='',openfda_url='',openfda_last_updated='',openfda_error='')
  if x in possible:
   url,j,updated,error=checks[x['application']];x.update(openfda_url=url,openfda_last_updated=updated,openfda_error=error)
   prod=any(str(p.get('product_number','')).lstrip('0')==x['product_number'].lstrip('0') and norm(p.get('brand_name'))==norm(x['fda_product']) and len(p.get('active_ingredients',[]))==1 and norm(p['active_ingredients'][0].get('name'))==norm(x['fda_ingredient']) for p in j.get('products',[]))
   sub=any(s.get('submission_type')=='ORIG' and s.get('submission_status')=='AP' and s.get('submission_status_date')==x['approval_date'].replace('-','') and str(s.get('submission_number','')).lstrip('0')==x['submission_number'].lstrip('0') for s in j.get('submissions',[]))
   if prod and sub:
    review=REVIEW.get((x['drug_key'],x['application'],norm(x['fda_ingredient'])))
    x.update(decision='verified_label_alias' if review else 'verified_exact',reason=review[0] if review else 'unique complete generic and single FDA ingredient; FDA API confirms product and original approval',identity_url=review[1] if review else '')
   else:x['reason']='FDA API product or original approval missing or unavailable; hold'
 hits.sort(key=lambda x:(x['drug_key'],x['approval_date'],x['application'],x['product_number'],x['submission_number']))
 grouped=collections.defaultdict(list)
 for x in hits:grouped[x['drug_key']].append(x)
 decisions=[]
 for key,d in sorted(cohort.items()):
  rows=grouped[key];verified=[x for x in rows if x['decision'].startswith('verified_')];selected=(verified or rows or [None])[0]
  item=dict(drug_key=key,generic=d.get('generic',''),name=d.get('name',''),source_ids='|'.join(d.get('source_ids',[])),decision=verified[0]['decision'] if verified else 'hold' if rows else 'no_lead',lead_count=len(rows),verified_record_count=len(verified))
  if selected:item.update({k:selected[k] for k in ('fda_ingredient','fda_product','application','product_number','submission_number','approval_date','duplicate_identity_keys','fda_url','openfda_url','identity_url','reason')})
  decisions.append(item)
 fields=['drug_key','generic','name','source_ids','methods','fda_ingredient','fda_product','application','product_number','submission_number','approval_date','duplicate_identity_keys','fda_url','decision','reason','identity_url','openfda_url','openfda_last_updated','openfda_error']
 output(a.out_dir,'fda-next-evidence.csv',hits,fields)
 output(a.out_dir,'fda-next-decisions.csv',decisions,['drug_key','generic','name','source_ids','decision','lead_count','verified_record_count','fda_ingredient','fda_product','application','product_number','submission_number','approval_date','duplicate_identity_keys','fda_url','openfda_url','identity_url','reason'])
 counts=collections.Counter(x['decision'] for x in decisions);summary={'dataset_sha256':sha(a.dataset),'fda_snapshot_sha256':sha(a.fda_zip),'historical_alias_sha256':sha(alias_path),'dataset_drugs':len(drugs),'visible_without_fda':len(cohort),'decisions':dict(counts),'evidence_rows':len(hits),'api_applications':len(applications),'verified_examples':[{k:x.get(k,'') for k in ('drug_key','fda_ingredient','application','approval_date','duplicate_identity_keys')} for x in decisions if x['decision'].startswith('verified_')][:15]}
 with (a.out_dir/'fda-next-summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,indent=2)+'\n')
 print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
