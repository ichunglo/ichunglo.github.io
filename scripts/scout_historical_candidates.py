"""Export unverified exact-name historical target leads for a fixed OT snapshot."""
import argparse
import csv, json, sqlite3, hashlib, re, collections
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('--ot-db',type=Path,required=True)
parser.add_argument('--historical-db',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
parser.add_argument('--chembl-cache-dir',type=Path)
args=parser.parse_args()
OT=args.ot_db.resolve(); HIST=args.historical_db.resolve(); OUT=args.out.resolve()
OUT.mkdir(parents=True,exist_ok=True)
for name in ('candidates.csv','cohort-and-identity.csv','summary.json'):
    if (OUT/name).exists():raise FileExistsError(OUT/name)
def connect(p): return sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
def norm(s): return ' '.join((s or '').casefold().split())
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def write(name, rows, fields):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader();w.writerows(rows)

with connect(OT) as db: all_ot=[json.loads(x[0]) for x in db.execute('select details_json from drug')]
cohort=[r for r in all_ot if r['target']['id']=='unclear' and r['target_count']==0 and not r['mechanisms']]
# This count describes the published v7 input and is reported, not imposed on future snapshots.
otnames=collections.defaultdict(set)
for r in all_ot: otnames[norm(r['generic'])].add(r['key'])
with connect(HIST) as db:
    db.row_factory=sqlite3.Row
    drugs=[dict(r) for r in db.execute('select * from drugs')]
    evidence=collections.defaultdict(list)
    for r in db.execute('''select e.*, t.target_name,t.gene_symbol,t.uniprot_id,t.organism,r.association_scope,r.source_target_forms_json from relationship_evidence e join targets t on t.target_id=e.target_id join relationships r on r.drug_id=e.drug_id and r.target_id=e.target_id'''):
        evidence[r['drug_id']].append(dict(r))
    shared={r[0] for r in db.execute('select drug_id from shared_name_members')}
    aliases=collections.defaultdict(set)
    for did,alias in db.execute('select drug_id,alias from drug_aliases'): aliases[norm(alias)].add(did)
names=collections.defaultdict(list)
for d in drugs: names[norm(d['drug_name'])].append(d)
cache=collections.defaultdict(list)
for p in sorted(args.chembl_cache_dir.glob('**/chembl-mech-CHEMBL*.json') if args.chembl_cache_dir else []):
    try:
        data=json.loads(p.read_text(encoding='utf-8-sig'))
        for m in data.get('mechanisms',[]): cache[m.get('molecule_chembl_id','')].append((p,m))
    except (ValueError,AttributeError): pass

candidates=[]; queue=[]; metrics=collections.Counter(); used_cache={}
for r in cohort:
    key=norm(r['generic']); hits=names.get(key,[]); alias_hits=aliases.get(key,set()); flags=[]
    if len(otnames[key])!=1: flags.append('multiple OT generic names')
    if len(hits)>1: flags.append('multiple historical canonical names')
    if len(alias_hits | {d['drug_id'] for d in hits})>1: flags.append('historical alias collision')
    if len(r['source_ids'])>1: flags.append('multiple OT source IDs; salt grouping')
    if re.search(r'\b(?:cells?|vaccine|extract|mixture|plasma|immunoglobulin|virus|bacteria|microbiota)\b',key): flags.append('generic biological/product description')
    if any(d['is_combination'] for d in hits): flags.append('source combination')
    if any(d['drug_id'] in shared or d['drug_identity_note'] for d in hits): flags.append('historical identity note or shared-name group')
    strict=len(hits)==1 and len(otnames[key])==1 and not flags
    with_evidence=[d for d in hits if evidence[d['drug_id']]]
    metrics['cohort']+=1; metrics['canonical_exact_any']+=bool(hits);metrics['canonical_exact_unique_both']+=len(hits)==1 and len(otnames[key])==1
    metrics['strict_identity_name']+=strict; metrics['strict_with_evidence']+=strict and bool(with_evidence)
    metrics['exact_with_evidence_any']+=bool(with_evidence);metrics['flagged_exact']+=bool(hits) and bool(flags)
    metrics['alias_only_candidates']+=not hits and bool(alias_hits)
    queue.append(dict(ot_key=r['key'],ot_generic=r['generic'],ot_ids='|'.join(r['source_ids']),historical_ids='|'.join(d['drug_id'] for d in hits),historical_alias_ids='|'.join(sorted(alias_hits)),strict_name_match=int(strict),risk_flags='; '.join(flags),evidence_count=sum(len(evidence[d['drug_id']]) for d in hits)))
    for d in hits:
        for e in evidence[d['drug_id']]:
            candidates.append(dict(ot_key=r['key'],ot_generic=r['generic'],ot_ids='|'.join(r['source_ids']),match_tier='strict exact canonical name' if strict else 'risk flagged exact canonical name',risk_flags='; '.join(flags),historical_drug_id=d['drug_id'],historical_drug_name=d['drug_name'],historical_identity_note=d['drug_identity_note'],**e))
    for chembl in r['source_ids']:
        seen=set()
        for p,m in cache.get(chembl,[]):
            sig=json.dumps(m,sort_keys=True)
            if sig in seen: continue
            seen.add(sig); used_cache[str(p)]=sha(p)
            candidates.append(dict(ot_key=r['key'],ot_generic=r['generic'],ot_ids='|'.join(r['source_ids']),match_tier='exact ChEMBL molecule ID',risk_flags='OT grouped IDs require review' if len(r['source_ids'])>1 else '',source='ChEMBL cached mechanism',source_drug_id=chembl,source_target_id=m.get('target_chembl_id'),target_name=m.get('mechanism_of_action'),mechanism_or_role=m.get('action_type'),source_status=str(m.get('max_phase','')),source_url='https://www.ebi.ac.uk/chembl/explore/compound/'+chembl,source_detail=json.dumps({'cache':str(p),'mec_id':m.get('mec_id'),'mechanism_refs':m.get('mechanism_refs'),'variant_sequence':m.get('variant_sequence'),'direct_interaction':m.get('direct_interaction'),'mechanism_comment':m.get('mechanism_comment')},ensure_ascii=False)))
sources=collections.defaultdict(set)
for x in candidates: sources[x['source']].add(x['ot_key'])
strictsources=collections.defaultdict(set)
for x in candidates:
    if x['match_tier']=='strict exact canonical name': strictsources[x['source']].add(x['ot_key'])
metrics.update({f'drugs_with_{k}':len(v) for k,v in sources.items()});metrics.update({f'strict_drugs_with_{k}':len(v) for k,v in strictsources.items()})
metrics['candidate_rows']=len(candidates);metrics['cache_files_used']=len(used_cache)
fields=['ot_key','ot_generic','ot_ids','match_tier','risk_flags','historical_drug_id','historical_drug_name','historical_identity_note','source','evidence_id','source_drug_id','source_target_id','target_id','target_name','gene_symbol','uniprot_id','organism','association_scope','source_status','mechanism_or_role','source_url','source_detail','source_target_forms_json','original_drug_id','original_target_id']
write('candidates.csv',candidates,fields)
write('cohort-and-identity.csv',queue,['ot_key','ot_generic','ot_ids','historical_ids','historical_alias_ids','strict_name_match','risk_flags','evidence_count'])
(OUT/'summary.json').write_text(json.dumps({'counts':dict(metrics),'sources':{str(OT):sha(OT),str(HIST):sha(HIST)},'used_chembl_cache_sha256':used_cache},indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print(json.dumps(dict(metrics),indent=2))
