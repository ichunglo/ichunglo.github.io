"""Screen FDA original approvals for dataset drugs lacking has_fda; produce audit-only files."""
import argparse, collections, concurrent.futures, csv, datetime, hashlib, json, re, sys, urllib.parse, urllib.request, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fda_bulk_match as base
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'data/unified-landscape'
PRIORITY={'trastuzumab deruxtecan','eltrombopag','maralixibat','rucaparib','ianalumab'}
# Evidence-reviewed mappings, each tied to one specific FDA application and ingredient.
REVIEW={
 ('eltrombopag','NDA022291','eltrombopag olamine'):('salt; FDA product label states equivalence to eltrombopag free acid','https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/022291s041%2C207027s020lbl.pdf'),
 ('maralixibat','NDA214662','maralixibat chloride'):('salt; FDA label identifies maralixibat as its chloride salt','https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/219485s000lbl.pdf'),
 ('rucaparib','NDA209115','rucaparib camsylate'):('salt; FDA original label states equivalence to rucaparib','https://www.accessdata.fda.gov/drugsatfda_docs/nda/2016/209115Orig1s000Lbl.pdf'),
 ('trastuzumab deruxtecan','BLA761139','fam-trastuzumab deruxtecan-nxki'):('FDA review identifies T-DXd as fam-trastuzumab deruxtecan-nxki; dataset Enhertu brand and whole conjugate agree','https://www.accessdata.fda.gov/drugsatfda_docs/nda/2023/761139Orig1s021.pdf'),
 ('cabozantinib','NDA203756','cabozantinib s-malate'):('FDA label describes COMETRIQ as cabozantinib S-malate salt','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA203756%22&limit=1'),
 ('escitalopram','NDA021323','escitalopram oxalate'):('FDA label states escitalopram is present as oxalate salt','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA021323%22&limit=1'),
 ('etrasimod','NDA216956','etrasimod arginine'):('FDA label states etrasimod is supplied as etrasimod arginine and states equivalent dose','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA216956%22&limit=1'),
 ('naloxegol','NDA204760','naloxegol oxalate'):('FDA label identifies naloxegol oxalate as active ingredient of MOVANTIK naloxegol','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA204760%22&limit=1'),
 ('nintedanib','NDA205832','nintedanib esylate'):('FDA label states nintedanib is presented as its esylate salt','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA205832%22&limit=1'),
 ('pasireotide','NDA200677','pasireotide diaspartate'):('FDA label describes pasireotide diaspartate as a salt in SIGNIFOR pasireotide','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA200677%22&limit=1'),
 ('patiromer','NDA205739','patiromer sorbitex calcium'):('FDA label identifies patiromer as active moiety of patiromer sorbitex calcium','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA205739%22&limit=1'),
 ('seladelpar','NDA217899','seladelpar lysine'):('FDA label states seladelpar is present as lysine dihydrate salt','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA217899%22&limit=1'),
 ('sunitinib','NDA021938','sunitinib malate'):('FDA label states sunitinib is present as its malate salt','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA021938%22&limit=1'),
 ('taletrectinib','NDA219713','taletrectinib adipate'):('FDA label identifies taletrectinib adipate as the monoadipate in IBTROZI taletrectinib','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA219713%22&limit=1'),
 ('telotristat ethyl','NDA208794','telotristat etiprate'):('FDA label identifies telotristat etiprate as hippurate salt of telotristat ethyl','https://api.fda.gov/drug/label.json?search=openfda.application_number%3A%22NDA208794%22&limit=1'),
}
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def api(app):
 url='https://api.fda.gov/drug/drugsfda.json?'+urllib.parse.urlencode({'search':f'application_number:"{app}"','limit':1})
 try:
  with urllib.request.urlopen(url,timeout=25) as response: j=json.load(response)
  return url,j['results'][0],j.get('meta',{}).get('last_updated',''),''
 except Exception as exc:return url,{},'',str(exc)
def write(name,rows,fields):
 with (OUT/name).open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--fda-zip',type=Path,default=base.DEFAULT_ZIP);parser.add_argument('--dataset',type=Path,default=base.DATA);args=parser.parse_args()
 drugs=json.loads(args.dataset.read_text(encoding='utf-8'))['drugs']; assert len({d['key'] for d in drugs})==len(drugs)
 with zipfile.ZipFile(args.fda_zip) as z: apps=base.table(z,'Applications.txt'); products=base.table(z,'Products.txt'); submissions=base.table(z,'Submissions.txt')
 types={a['ApplNo']:a['ApplType'].strip() for a in apps}; orig=collections.defaultdict(list)
 for s in submissions:
  day=base.valid_date(s['SubmissionStatusDate']); typ=types.get(s['ApplNo'])
  if typ in ('NDA','BLA') and s['SubmissionType'].strip()=='ORIG' and s['SubmissionStatus'].strip()=='AP' and day:orig[s['ApplNo']].append((day,s['SubmissionNo'].strip()))
 idx=collections.defaultdict(list); brands=collections.defaultdict(list)
 for d in drugs:
  n=base.normalize(d.get('generic',''))
  if len(n)>=4 and base.valid_single(n):idx[n].append(d)
  if not d.get('has_fda'):
   for b in [d.get('name',''),*d.get('brands',[])]:
    b=base.normalize(b)
    if len(b)>=4 and b!=n:brands[b].append(d)
 hits=collections.defaultdict(list)
 for p in products:
  app=p['ApplNo']; ingredient=base.normalize(p['ActiveIngredient']); brand=base.normalize(p['DrugName'])
  if app not in orig or not base.valid_single(ingredient):continue
  words=ingredient.split(); names={' '.join(words[:j]) for j in range(1,len(words)+1)}
  matches={}
  for name in names:
   for d in idx.get(name,[]):
    if not d.get('has_fda'):matches[d['key']]=(d,'exact' if name==ingredient and len(idx[name])==1 else 'ingredient_prefix_review')
  for d in brands.get(brand,[]):matches.setdefault(d['key'],(d,'brand_review'))
  for d,method in matches.values():
   for day,sub in orig[app]:hits[d['key']].append(dict(drug=d,ingredient=ingredient,product=p['DrugName'],product_number=p['ProductNo'],app=types[app]+app,day=day,sub=sub,method=method))
 # A previously reviewed conjugate mapping is included even if no brand is present.
 for (key,app,ing),_ in REVIEW.items():
  if key not in hits and any(d['key']==key and not d.get('has_fda') for d in drugs):
   d=next(d for d in drugs if d['key']==key)
   for p in products:
    if types.get(p['ApplNo'],'')+p['ApplNo']==app and base.normalize(p['ActiveIngredient'])==ing:
     for day,sub in orig[p['ApplNo']]:hits[key].append(dict(drug=d,ingredient=ing,product=p['DrugName'],product_number=p['ProductNo'],app=app,day=day,sub=sub,method='reviewed_alias'))
 selected={}
 for key,items in hits.items():
  # Never use unrelated brand/prefix hits to assert the earliest approved product.
  exact=[x for x in items if x['method']=='exact']; reviewed=[x for x in items if (key,x['app'],x['ingredient']) in REVIEW]
  pool=reviewed or exact or items
  selected[key]=sorted(pool,key=lambda x:(x['day'],x['app'],x['product_number'],x['sub']))[0]
 app_list=sorted({x['app'] for x in selected.values()})
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex: checks=dict(zip(app_list,ex.map(api,app_list)))
 rows=[]
 for key,x in sorted(selected.items()):
  d=x['drug']; url,result,updated,error=checks[x['app']]; prod=next((p for p in result.get('products',[]) if p.get('product_number')==x['product_number'] and base.normalize(p.get('brand_name',''))==base.normalize(x['product']) and any(base.normalize(a.get('name',''))==x['ingredient'] for a in p.get('active_ingredients',[]))),None)
  sub=any(s.get('submission_type')=='ORIG' and s.get('submission_status')=='AP' and s.get('submission_status_date')==x['day'].replace('-','') and str(int(s.get('submission_number','0')))==str(int(x['sub'] or '0')) for s in result.get('submissions',[]))
  mapping=REVIEW.get((key,x['app'],x['ingredient'])); verification=bool(prod and sub)
  decision='verified_product_match' if verification and (mapping or x['method']=='exact') else 'review_required'
  rows.append(dict(drug_key=key,generic=d.get('generic',''),name=d.get('name',''),source_ids='|'.join(d.get('source_ids',[])),website_included=str(bool(d.get('website_included'))).lower(),priority_overlap=str(key in PRIORITY).lower(),decision=decision,match_method=x['method'],fda_ingredient=x['ingredient'],fda_product=x['product'],application=x['app'],product_number=x['product_number'],submission_number=x['sub'],approval_date=x['day'],approval_year=x['day'][:4],identity_basis=mapping[0] if mapping else ('unique complete ingredient name' if x['method']=='exact' else 'unverified prefix or brand; do not infer identity'),identity_evidence_url=mapping[1] if mapping else '',fda_application_url='https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo='+x['app'][3:],openfda_url=url,openfda_product_and_orig_match=str(verification).lower(),openfda_last_updated=updated,openfda_error=error,possible_dataset_overlap=' | '.join(sorted({other['key'] for other in drugs if other['key']!=key and (base.normalize(other.get('generic',''))==x['ingredient'] or (len(base.normalize(x['product']))>=4 and base.normalize(x['product']) in {base.normalize(v) for v in [other.get('name',''),*other.get('brands',[])]}))})),date_scope='approved original application date; not proven first approval of ingredient or product presentation'))
 fields=list(rows[0]) if rows else ['drug_key','decision'];write('fda-all-years-decisions.csv',rows,fields)
 evidence=[]
 for key,items in sorted(hits.items()):
  for x in sorted(items,key=lambda y:(y['day'],y['app'],y['product_number'],y['sub'])):
   evidence.append(dict(drug_key=key,match_method=x['method'],fda_ingredient=x['ingredient'],fda_product=x['product'],application=x['app'],product_number=x['product_number'],submission_number=x['sub'],approval_date=x['day'],selected=str(x is selected[key]).lower()))
 write('fda-all-years-snapshot-evidence.csv',evidence,['drug_key','match_method','fda_ingredient','fda_product','application','product_number','submission_number','approval_date','selected'])
 # Post-snapshot FDA Purple Book evidence, intentionally separate from snapshot counts.
 external=[]
 target=next((d for d in drugs if d['key']=='ianalumab' and not d.get('has_fda')),None)
 if target:
  url,result,updated,error=api('BLA761479')
  product=next((p for p in result.get('products',[]) if p.get('product_number')=='001' and base.normalize(p.get('brand_name',''))=='khondaya' and any(base.normalize(a.get('name',''))=='ianalumab-bdux' for a in p.get('active_ingredients',[]))),None)
  origok=any(x.get('submission_type')=='ORIG' and x.get('submission_status')=='AP' and x.get('submission_status_date')=='20261214' for x in result.get('submissions',[]))
  external.append(dict(drug_key='ianalumab',dataset_generic=target['generic'],source_ids='|'.join(target.get('source_ids',[])),website_included=str(bool(target.get('website_included'))).lower(),decision='verified_fda_product_core_name_identity_review',fda_product='KHONDAYA',fda_ingredient='IANALUMAB-BDUX',application='BLA761479',product_number='001',approval_date='2026-12-14',openfda_match=str(bool(product and origok)).lower(),openfda_url=url,openfda_last_updated=updated,openfda_error=error,purple_book_url='https://www.accessdata.fda.gov/scripts/purplebooksearch/index.cfm?blaNo=761479&event=productdetails',identity_basis='FDA product proper name has ianalumab core; confirm dataset CHEMBL4594357 identity before integration; do not automatically generalize biologic suffixes',snapshot_status='application absent in local snapshot'))
 write('fda-all-years-post-snapshot.csv',external,['drug_key','dataset_generic','source_ids','website_included','decision','fda_product','fda_ingredient','application','product_number','approval_date','openfda_match','openfda_url','openfda_last_updated','openfda_error','purple_book_url','identity_basis','snapshot_status'])
 stats=collections.Counter(r['decision'] for r in rows); accepted=[r for r in rows if r['decision']=='verified_product_match']; pdrugs=[d for d in drugs if d['key'] in PRIORITY]; missing=[d['key'] for d in pdrugs if d['key'] not in hits]
 report=f'''# FDA all-years independent match audit\n\nInput dataset SHA-256 `{sha(args.dataset)}`; {len(drugs)} unique drugs, {sum(not d.get('has_fda') for d in drugs)} without FDA evidence, {sum(not d.get('has_fda') and d.get('website_included') for d in drugs)} website included. Snapshot SHA-256 `{sha(args.fda_zip)}`; local filename {args.fda_zip.name} suggests 2026-11-02, download date unverified. FDA describes [Drugs@FDA](https://www.fda.gov/drugs/drug-approvals-and-databases/about-drugsfda) as containing most products approved since 1939.\n\n{len(rows)} distinct drugs had at least one screened lead; {len(evidence)} product/submission lead rows. Decisions: {dict(stats)}. Verified matches: {len(accepted)}, of which {sum(int(r['approval_year'])<2015 for r in accepted)} before 2015 and {sum(r['website_included']=='true' for r in accepted)} website included. Priority matches: {', '.join(r['drug_key'] for r in accepted if r['priority_overlap']=='true') or 'none'}; priority records with no lead: {', '.join(missing) or 'none'}. These overlap the user's independent review and require deduplication. Separately, `fda-all-years-post-snapshot.csv` records the FDA Purple Book and openFDA ianalumab-bdux approval (2026-12-14, BLA761479); dataset-to-product identity requires additional biologic review and it is excluded from snapshot match counts.\n\nAll FDA approvals are from the local FDA applications, products and submissions tables; no year cutoff. Only NDA/BLA, whole single-ingredient product records, original submissions with AP status and valid dates are included. Screening uses unique exact generic names, generic ingredient prefixes, and exact dataset names/brands; a brand or prefix is a lead only. FDA openFDA confirms selected application, product number, brand, whole ingredient, and original AP date. An accepted variant also requires the explicit FDA label/review mapping in the script. Errors or disagreements remain review-required. openFDA is an independent current FDA endpoint but derived from FDA records and does not independently establish identity.\n\n`fda-all-years-decisions.csv` is one decision per drug; `fda-all-years-snapshot-evidence.csv` retains all lead product and submission rows, including competing dates and potentially unrelated prefix/brand hits. Earliest selected reviewed evidence is not proven earliest approval across all salts, brands, combinations, missing records, or biologics. Application dates need not be specific product presentation approval dates. Do not treat unreviewed leads as verified; inspect additional related rows. Dataset identity needs independent chemical or biologic source review, especially distinct salt entries already in the dataset. No match does not imply unapproved. No claim about current marketing, indications, targets or approval withdrawal is made. API results may change; all verification is as returned at execution.\n\nFor integration, independently review accepted rows against dataset source IDs and existing salt/conjugate rows, deduplicate at the intended drug/moiety granularity, preserve application, product, submission, identity URL and approval date, and distinguish application date from verified earliest ingredient year. Add reviewed evidence through a separate builder change, recompute `has_fda`, `first_fda_year`, window membership and summary counts, then run existing unified validations. No common builder, dashboard or published artifacts were modified. Reproduce using `python scripts/fda-all-years-match.py --fda-zip <snapshot.zip>`; the FDA API is required.\n'''
 (OUT/'fda-all-years-report.md').write_text(report,encoding='utf-8');print(report)
if __name__=='__main__':main()
