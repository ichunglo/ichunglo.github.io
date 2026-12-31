"""Bulk historical matching against the saved, preselected registry snapshot."""
import argparse
import collections
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

import duckdb
from clinical_arm_filter import intervention_eligible, norm
from build_opentargets_single_agent import base_name, target_class

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'

def main():
    p=argparse.ArgumentParser();p.add_argument('--ot-input-dir',type=Path,required=True)
    p.add_argument('--arm-dir',type=Path,required=True);p.add_argument('--output-json',type=Path,required=True)
    p.add_argument('--historical-db',type=Path,required=True)
    p.add_argument('--output-log',type=Path,required=True);a=p.parse_args()
    if a.output_json.exists() or a.output_log.exists():raise FileExistsError('Choose new output paths')
    base=json.loads((DATA/'generated/opentargets-single-agent-2026.json').read_text(encoding='utf8'))
    history=json.loads((DATA/'generated/audited-landscape-fda2026.json').read_text(encoding='utf8'))
    with sqlite3.connect(a.historical_db.resolve().as_uri()+'?mode=ro',uri=True) as historical_db:
        historical_db.row_factory=sqlite3.Row
        source_rows=collections.defaultdict(list)
        for r in historical_db.execute('select * from relationship_evidence'):
            row=dict(r);source_rows[(row['drug_id'],row['target_id'])].append(row)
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
    arms=collections.defaultdict(list)
    historical_names={norm(d['name']) for d in history['drugs'] if len(norm(d['name']))>=5}
    for entry in arm_manifest['years']:
        path=a.arm_dir/f"arms-{entry['year']}.jsonl"
        if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('Arm snapshot checksum mismatch')
        with path.open(encoding='utf8') as f:
            for line in f:
                study=json.loads(line); nct=study['protocolSection']['identificationModule']['nctId'].lower()
                for intervention in study['protocolSection'].get('armsInterventionsModule',{}).get('interventions',[]):
                    for label in [intervention.get('name','')]+(intervention.get('otherNames') or []):
                        n=norm(label)
                        if n in historical_names: arms[n].append((nct,study,label))
    manifest=json.loads((a.ot_input_dir/'manifest.json').read_text(encoding='utf8'))
    for entry in manifest['files']:
        if entry['file'] in {'drug_molecule.parquet','drug_mechanism_of_action.parquet','target.parquet','clinical_report.parquet'}:
            if hashlib.sha256((a.ot_input_dir/entry['file']).read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('OT snapshot checksum mismatch: '+entry['file'])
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
    moas=collections.defaultdict(set); mechanism_rows=collections.defaultdict(list)
    for mids,tids,description,action,refs in db.execute('select chemblIds,targets,mechanismOfAction,actionType,"references" from read_parquet(?)',[str(a.ot_input_dir/'drug_mechanism_of_action.parquet')]).fetchall():
        for did in (mids or []):
            moas[did].update(tid for tid in (tids or []) if tid in targets)
            mechanism_rows[did].append({'targets':tids,'mechanism':description,'action':action,'references':refs})
    fda=collections.defaultdict(list)
    trial_reports=collections.defaultdict(list)
    for rid,phase,items in db.execute("select id,trialPhase,drugs from read_parquet(?) where source='ClinicalTrials.gov' and trialStudyType='INTERVENTIONAL' and len(qualityControls)=0 and len(drugs)=1",[str(a.ot_input_dir/'clinical_report.parquet')]).fetchall():
        if phase in {'EARLY_PHASE1','PHASE1','PHASE2','PHASE3','PHASE1/PHASE2','PHASE2/PHASE3'}:
            trial_reports[rid.lower()].append({'phase':phase,'drug_id':items[0].get('drugId'),'drug_name':items[0].get('drugFromSource')})
    for rid,year,url,items in db.execute("select id,year,url,drugs from read_parquet(?) where provider='FDA' and origin='REGULATORY_AGENCY' and clinicalStage='APPROVAL'",[str(a.ot_input_dir/'clinical_report.parquet')]).fetchall():
        if len(items or [])!=1:continue
        x=items[0]
        if x.get('drugId') and year:fda[x['drugId']].append({'id':rid,'year':year,'url':url or '', 'name':x.get('drugFromSource') or '', 'stage':'APPROVAL'})
    with (DATA/'opentargets-26.12/curated-nontarget.csv').open(encoding='utf-8-sig',newline='') as f:
        support={norm(x['drug_key']) for x in csv.DictReader(f) if x['category']!='conventional cytotoxic chemotherapy'}
    prior=json.loads((DATA/'unified-landscape/historical-enrichment.json').read_text(encoding='utf8'))['drugs']
    base_ids.update({sid:d['key'] for d in prior for sid in d['source_ids']});base_keys.update(d['key'] for d in prior)
    output=[]; log=[]; used_ids=set(base_ids);used_keys=set(base_keys)
    for hid in sorted(links):
        hist=historical_drugs[hid];name=hist['name'];norm_name=norm(name); candidate=aliases.get(norm_name,set());rel=links[hid]
        row={'historical_id':hid,'historical_name':name,'candidate_chembl_ids':'|'.join(sorted(candidate)),'decision':'','study_id':'','selected_target_id':''}
        def finish(reason):row['decision']=reason;log.append(row)
        if norm_name not in arms:
            finish('no exact historical name in registry snapshot');continue
        if hnames[norm_name]!=1 or len(candidate)!=1:
            finish('ambiguous or unmatched drug identifier');continue
        did=next(iter(candidate));mol=molecules[did];key=base_name(mol['name'])
        if did in base_ids or key in base_keys or base_name(name) in base_keys:
            finish('already represented in Open Targets cohort');continue
        if did in used_ids or key in used_keys:
            finish('duplicate of another added drug');continue
        if norm_name in support or norm(key) in support:
            finish('identified supportive or replacement treatment');continue
        if len(rel)!=1 or not rel[0].get('association_clinical'):
            finish('multiple or uncertain historical target assertions');continue
        link=rel[0];ht=historical_targets.get(link['t'],{});gene=(ht.get('gene') or '').strip().upper()
        if not link.get('primary'):
            finish('historical association not source-labeled primary');continue
        source_evidence=source_rows[(hid,link['t'])]
        if not any((r.get('mechanism_or_role') or '').casefold()=='primary' for r in source_evidence):
            finish('primary source row missing from historical database');continue
        if (ht.get('organism') or '').casefold() not in ('human','homo sapiens') or len(target_genes[gene])!=1:
            finish('historical target identity not uniquely mapped');continue
        proposed=target_genes[gene][0]; mt=moas[did]
        if len(mt)>1 or (len(mt)==1 and proposed['id'] not in mt):
            finish('Open Targets mechanism is multiple or conflicts');continue
        if not mt:
            finish('no corroborating Open Targets mechanism; potential shared code');continue
        eligible=[]
        seen_studies=set()
        for nct,study,matched_label in arms[norm_name]:
            if nct in seen_studies:continue
            reports=[r for r in trial_reports[nct] if r['drug_id']==did]
            if len(reports)!=1:continue
            arm,reason=intervention_eligible(study,matched_label,{name},lambda x:x)
            if not arm:continue
            # Do not promote a registry otherName which might name a component
            # of a different intervention, or an arm named for another therapy.
            if norm_name not in norm(arm['intervention_name']) or norm_name not in norm(arm['arm_label']):continue
            date=study['protocolSection'].get('statusModule',{}).get('startDateStruct',{}).get('date','')
            if not re.match(r'^20\d\d',date) or not 2015<=int(date[:4])<=2026 or date[:10]>arm_manifest['version_after']['dataTimestamp'][:10]:continue
            eligible.append({'id':nct,'url':'https://clinicaltrials.gov/study/'+nct.upper(), 'year':int(date[:4]),
                             'name':matched_label,'stage':reports[0]['phase'],'opentargets_trial_report':reports[0],**arm})
            seen_studies.add(nct)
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
          'target_assignment':'single historical source-reported primary target; not independently verified',
          'target_count':1,'target_evidence':{'source_url':'https://doi.org/10.1038/s41573-026-01530-3',
             'evidence':'Historical source labels this association primary; a single Open Targets mechanism agrees. Neither is independently verified.',
             'historical_link':link,'historical_source_rows':source_evidence,'opentargets_mechanisms':mechanism_rows[did]},
          'possible_target_records':[],'supplier_catalog_status':'not screened in these supplier catalogs','supplier_catalog_leads':[],
          'mechanisms':[],'curation':[],'has_trial':True,'has_fda':bool(evidence),'has_fda_window':window,
          'trial_count':len(eligible),'first_trial_year':eligible[0]['year'],'first_fda_year':first,
          'trial_evidence':eligible[:5],'fda_evidence':evidence[:5],'fda_window_evidence':[x for x in evidence if window and x['year']==first][:5],
          '_historical_id':hid})
        used_ids.add(did);used_keys.add(key);row['study_id']=eligible[0]['id'];row['selected_target_id']=proposed['id'];finish('added: unique ChEMBL identity and qualifying experimental arm')
    a.output_json.parent.mkdir(parents=True,exist_ok=True)
    a.output_json.write_text(json.dumps({'drugs':output,'arm_snapshot':arm_manifest['version_after'],
        'historical_source_sha256':hashlib.sha256((DATA/'generated/audited-landscape-fda2026.json').read_bytes()).hexdigest(),
        'historical_database_sha256':hashlib.sha256(a.historical_db.read_bytes()).hexdigest(),
        'prior_enrichment_sha256':hashlib.sha256((DATA/'unified-landscape/historical-enrichment.json').read_bytes()).hexdigest(),
        'base_cohort_sha256':hashlib.sha256((DATA/'generated/opentargets-single-agent-2026.json').read_bytes()).hexdigest(),
        'ot_source_manifest_sha256':hashlib.sha256((a.ot_input_dir/'manifest.json').read_bytes()).hexdigest(),
        'arm_manifest_sha256':hashlib.sha256((a.arm_dir/'manifest.json').read_bytes()).hexdigest()},ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    a.output_log.parent.mkdir(parents=True,exist_ok=True)
    with a.output_log.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['historical_id','historical_name','candidate_chembl_ids','decision','study_id','selected_target_id']);w.writeheader();w.writerows(log)
    print('Historical records assessed:',len(log),'added:',len(output))
    print(dict(collections.Counter(x['decision'] for x in log)))

if __name__=='__main__':main()
