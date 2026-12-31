"""Add uniquely identified historical drug records with qualifying registry arms."""
import argparse
import collections
import csv
import hashlib
import json
import re
from pathlib import Path

import duckdb
from clinical_arm_filter import intervention_eligible, norm
from build_opentargets_single_agent import base_name, target_class

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'

def main():
    p=argparse.ArgumentParser();p.add_argument('--ot-input-dir',type=Path,required=True)
    p.add_argument('--arm-dir',type=Path,required=True);p.add_argument('--output-json',type=Path,required=True)
    p.add_argument('--output-log',type=Path,required=True);a=p.parse_args()
    if a.output_json.exists() or a.output_log.exists():raise FileExistsError('Choose new output paths')
    base=json.loads((DATA/'generated/opentargets-single-agent-2026.json').read_text(encoding='utf8'))
    history=json.loads((DATA/'generated/audited-landscape-fda2026.json').read_text(encoding='utf8'))
    arm_manifest=json.loads((a.arm_dir/'manifest.json').read_text(encoding='utf8'))
    base_ids={sid:d['key'] for d in base['drugs'] for sid in d['source_ids']}
    base_keys={d['key'] for d in base['drugs']}
    historical_drugs={d['id']:d for d in history['drugs']}; historical_targets={t['id']:t for t in history['targets']}
    hnames=collections.Counter(norm(d['name']) for d in history['drugs'])
    links=collections.defaultdict(list);wanted=set()
    for link in history['links']:
        links[link['d']].append(link)
        for evidence in link.get('recent',[]):
            m=re.search(r'NCT\d{8}',evidence.get('url',''),re.I)
            if m:wanted.add(m.group().lower())
    arms={}
    for entry in arm_manifest['years']:
        path=a.arm_dir/f"arms-{entry['year']}.jsonl"
        if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('Arm snapshot checksum mismatch')
        with path.open(encoding='utf8') as f:
            for line in f:
                study=json.loads(line); nct=study['protocolSection']['identificationModule']['nctId'].lower()
                if nct in wanted:arms[nct]=study
    db=duckdb.connect(); aliases=collections.defaultdict(set); molecules={}
    for did,name,kind,synonyms,brands in db.execute('select id,name,drugType,synonyms,tradeNames from read_parquet(?)',[str(a.ot_input_dir/'drug_molecule.parquet')]).fetchall():
        molecules[did]={'name':name,'kind':kind,'brands':[x.get('label','') for x in (brands or []) if x.get('label')]}
        for label in [name]+[x.get('label','') for x in (synonyms or []) if x.get('source')=='ChEMBL']:
            n=norm(label)
            if len(n)>=5:aliases[n].add(did)
    targets={r[0]:{'id':r[0],'gene':r[1] or '', 'name':r[2] or '', 'class':target_class(r[3])}
             for r in db.execute('select id,approvedSymbol,approvedName,targetClass from read_parquet(?)',[str(a.ot_input_dir/'target.parquet')]).fetchall()}
    target_genes=collections.defaultdict(list)
    for target in targets.values():
        if target['gene']:target_genes[target['gene'].upper()].append(target)
    moas=collections.defaultdict(set)
    for mids,tids in db.execute('select chemblIds,targets from read_parquet(?)',[str(a.ot_input_dir/'drug_mechanism_of_action.parquet')]).fetchall():
        for did in (mids or []):moas[did].update(tid for tid in (tids or []) if tid in targets)
    fda=collections.defaultdict(list)
    for rid,year,url,items in db.execute("select id,year,url,drugs from read_parquet(?) where provider='FDA' and origin='REGULATORY_AGENCY' and clinicalStage='APPROVAL'",[str(a.ot_input_dir/'clinical_report.parquet')]).fetchall():
        if len(items or [])!=1:continue
        x=items[0]
        if x.get('drugId') and year:fda[x['drugId']].append({'id':rid,'year':year,'url':url or '', 'name':x.get('drugFromSource') or '', 'stage':'APPROVAL'})
    with (DATA/'opentargets-26.12/curated-nontarget.csv').open(encoding='utf-8-sig',newline='') as f:
        support={norm(x['drug_key']) for x in csv.DictReader(f) if x['category']!='conventional cytotoxic chemotherapy'}
    output=[]; log=[]; used_ids=set(base_ids);used_keys=set(base_keys)
    for hid in sorted(links):
        hist=historical_drugs[hid];name=hist['name'];norm_name=norm(name); candidate=aliases.get(norm_name,set());rel=links[hid]
        if not any(x.get('recent') for x in rel):continue
        row={'historical_id':hid,'historical_name':name,'candidate_chembl_ids':'|'.join(sorted(candidate)),'decision':'','study_id':'','selected_target_id':''}
        def finish(reason):row['decision']=reason;log.append(row)
        if hnames[norm_name]!=1 or len(candidate)!=1:
            finish('ambiguous or unmatched drug identifier');continue
        did=next(iter(candidate));mol=molecules[did];key=base_name(mol['name'])
        if did in base_ids or key in base_keys:
            finish('already represented in Open Targets cohort');continue
        if did in used_ids or key in used_keys:
            finish('duplicate of another added drug');continue
        if norm_name in support or norm(key) in support:
            finish('identified supportive or replacement treatment');continue
        if len(rel)!=1 or not rel[0].get('association_clinical') or not rel[0].get('recent'):
            finish('multiple or uncertain historical target assertions');continue
        link=rel[0];ht=historical_targets.get(link['t'],{});gene=(ht.get('gene') or '').strip().upper()
        if (ht.get('organism') or '').casefold() not in ('human','homo sapiens') or len(target_genes[gene])!=1:
            finish('historical target identity not uniquely mapped');continue
        proposed=target_genes[gene][0]; mt=moas[did]
        if len(mt)>1 or (len(mt)==1 and proposed['id'] not in mt):
            finish('Open Targets mechanism is multiple or conflicts');continue
        if not mt:
            finish('no corroborating Open Targets mechanism; potential shared code');continue
        eligible=[]
        for evidence in link['recent']:
            m=re.search(r'NCT\d{8}',evidence.get('url',''),re.I);nct=m.group().lower() if m else ''
            if nct not in arms:continue
            study=arms[nct];mod=study['protocolSection'].get('armsInterventionsModule',{})
            exact=[alias for intervention in mod.get('interventions',[]) for alias in [intervention.get('name','')]+(intervention.get('otherNames') or []) if norm(alias)==norm_name]
            if not exact:continue
            arm,reason=intervention_eligible(study,exact[0],{name},lambda x:x)
            if not arm:continue
            date=study['protocolSection'].get('statusModule',{}).get('startDateStruct',{}).get('date','')
            if not re.match(r'^20\d\d',date) or not 2015<=int(date[:4])<=2026 or date[:10]>arm_manifest['version_after']['dataTimestamp'][:10]:continue
            eligible.append({'id':nct,'url':'https://clinicaltrials.gov/study/'+nct.upper(), 'year':int(date[:4]),
                             'name':exact[0],'stage':link.get('phase') or 'phase 1–3 registry query',**arm})
        if not eligible:
            finish('no qualifying identity-linked experimental arm in cached registry');continue
        eligible.sort(key=lambda x:(x['year'],x['id'])); evidence=sorted(fda.get(did,[]),key=lambda x:(x['year'],x['id']))
        first=evidence[0]['year'] if evidence else None;window=bool(first and 2015<=first<=2026)
        brands=sorted(set(mol['brands']),key=lambda x:(len(x),x.casefold()))
        # Preserve the registry identifier as an alias; show the ChEMBL generic name
        # unless a distinct product trade name is available.
        display=brands[0] if brands else mol['name'].lower()
        output.append({'key':key,'name':display,'generic':mol['name'],'brands':brands,'source_ids':[did],
          'category':[mol['kind'] or hist.get('category') or 'Unknown'], 'target':proposed,
          'target_assignment':'single historical source-reported target; primary not independently verified',
          'target_count':1,'target_evidence':{'source_url':(link.get('urls') or ['https://ttd.idrblab.cn/full-data-download'])[0],
             'evidence':'Historical source reports this single drug–target association; primary status is not independently verified.'},
          'possible_target_records':[],'supplier_catalog_status':'not screened in these supplier catalogs','supplier_catalog_leads':[],
          'mechanisms':[],'curation':[],'has_trial':True,'has_fda':bool(evidence),'has_fda_window':window,
          'trial_count':len(eligible),'first_trial_year':eligible[0]['year'],'first_fda_year':first,
          'trial_evidence':eligible[:5],'fda_evidence':evidence[:5],'fda_window_evidence':[x for x in evidence if window and x['year']==first][:5],
          '_historical_id':hid})
        used_ids.add(did);used_keys.add(key);row['study_id']=eligible[0]['id'];row['selected_target_id']=proposed['id'];finish('added: unique ChEMBL identity and qualifying experimental arm')
    a.output_json.parent.mkdir(parents=True,exist_ok=True)
    a.output_json.write_text(json.dumps({'drugs':output,'arm_snapshot':arm_manifest['version_after'],
        'historical_source_sha256':hashlib.sha256((DATA/'generated/audited-landscape-fda2026.json').read_bytes()).hexdigest(),
        'ot_source_manifest_sha256':hashlib.sha256((a.ot_input_dir/'manifest.json').read_bytes()).hexdigest(),
        'arm_manifest_sha256':hashlib.sha256((a.arm_dir/'manifest.json').read_bytes()).hexdigest()},ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    a.output_log.parent.mkdir(parents=True,exist_ok=True)
    with a.output_log.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['historical_id','historical_name','candidate_chembl_ids','decision','study_id','selected_target_id']);w.writeheader();w.writerows(log)
    print('Historical records assessed:',len(log),'added:',len(output))
    print(dict(collections.Counter(x['decision'] for x in log)))

if __name__=='__main__':main()
