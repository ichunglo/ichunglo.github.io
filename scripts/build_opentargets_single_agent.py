"""Build a dated, conservative single-agent Open Targets clinical snapshot."""
import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
from pathlib import Path
import duckdb
from clinical_arm_filter import intervention_eligible

SALTS=('dihydrochloride','hydrochloride','hydrobromide','dimesylate','dimesilate','dimaleate',
       'dihydrate','trihydrate','monohydrate','hemihydrate','phosphate','phosphates','sulfate',
       'sulphate','mesylate','mesilate','besylate','maleate','fumarate','succinate','citrate',
       'acetate','bitartrate','tartrate','strontium','tosylate','ditosylate','sodium','potassium','calcium','magnesium',
       'disodium','dipotassium','meglumine','lactate','tromethamine','hydroxide')

# Conventional cytotoxic examples, not an exhaustive drug-class vocabulary.
CURATION_DIR=Path(__file__).resolve().parents[1]/'data/opentargets-26.12'

def curated_rows(filename):
    with (CURATION_DIR/filename).open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    keys=[r['drug_key'] for r in rows]
    if len(keys)!=len(set(keys)):raise ValueError('Duplicate curation key in '+filename)
    return {r['drug_key']:r for r in rows}

def base_name(name):
    s=re.sub(r'\s+',' ',(name or '').strip().casefold())
    suffix=r'(?:'+'|'.join(SALTS)+r')'
    while True:
        new=re.sub(r'\s+'+suffix+r'$', '',s)
        if new==s:return s
        s=new

def combination(name):
    return bool(re.search(r'\s+\+\s+|\s+and\s+',name or '',re.I))

def target_class(classes):
    labels=[x.get('label','') for x in (classes or [])]
    for label in labels:
        if re.search(r'kinase',label,re.I):return 'Kinases'
    for label in labels:
        if re.search(r'g protein.coupled|gpcr',label,re.I):return 'GPCRs'
    for label in labels:
        if re.search(r'ion channel',label,re.I):return 'Ion channels'
    for label in labels:
        if re.search(r'transporter',label,re.I):return 'Transporters'
    if labels and labels[0]=='Enzyme':return 'Other enzymes'
    if labels and labels[0] in ('Membrane receptor','Nuclear receptor'):return 'Other receptors'
    if labels and labels[0]=='Surface antigen':return 'Surface proteins'
    return 'Other / unclear'

def main():
    p=argparse.ArgumentParser();p.add_argument('--input-dir',type=Path,required=True)
    p.add_argument('--output-json',type=Path,required=True);p.add_argument('--output-sqlite',type=Path,required=True)
    p.add_argument('--arm-dir',type=Path,required=True)
    p.add_argument('--output-decisions',type=Path)
    p.add_argument('--start',type=int,default=2015);p.add_argument('--end',type=int,default=2026);a=p.parse_args()
    if a.output_json.exists() or a.output_sqlite.exists():raise FileExistsError('Choose new output paths; existing files are not overwritten')
    manifest=json.loads((a.input_dir/'manifest.json').read_text(encoding='utf8'))
    if manifest['release']!='26.12':raise ValueError('Unexpected Open Targets release')
    for item in manifest['files']:
        path=a.input_dir/item['file']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('Source hash mismatch '+item['dataset'])
    db=duckdb.connect();root=a.input_dir
    candidates=collections.defaultdict(list)
    with (CURATION_DIR/'historical-target-candidates.csv').open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            if row['match_tier']!='strict exact canonical name' or row['risk_flags']:
                raise ValueError('Unaccepted historical candidate: '+row['ot_key'])
            candidates[row['ot_key']].append(row)
    overrides=curated_rows('curated-targets.csv'); curated_groups=curated_rows('curated-target-groups.csv'); non_target=curated_rows('curated-nontarget.csv'); named_overrides=curated_rows('curated-named-targets.csv')
    arm_manifest=json.loads((a.arm_dir/'manifest.json').read_text(encoding='utf8'))
    arm_records={}
    for part in arm_manifest['years']:
        path=a.arm_dir/f"arms-{part['year']}.jsonl"
        if hashlib.sha256(path.read_bytes()).hexdigest()!=part['sha256']:raise ValueError('Arm snapshot checksum mismatch')
        with path.open(encoding='utf8') as f:
            for line in f:
                study=json.loads(line);nct=study['protocolSection']['identificationModule']['nctId'].lower()
                if nct in arm_records:raise ValueError('Duplicate registry record '+nct)
                arm_records[nct]=study
    cutoff=dt.date.fromisoformat(arm_manifest['version_after']['dataTimestamp'][:10])
    audit=collections.Counter()
    decisions=[]
    supplier=collections.defaultdict(list)
    with (CURATION_DIR/'selleck-catalog-candidates.csv').open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            if not row['product_url'].startswith(('https://www.selleckchem.com/','https://www.selleck.cn/','https://file.selleckchem.com/')):
                raise ValueError('Unexpected supplier URL: '+row['product_url'])
            supplier[row['drug_key']].append(row)
    with (CURATION_DIR/'selleck-screened-drugs.csv').open(encoding='utf-8-sig',newline='') as f:
        supplier_screened={row['drug_key'] for row in csv.DictReader(f)}
    drugs=db.execute('select id,name,drugType,tradeNames from read_parquet(?)',[str(root/'drug_molecule.parquet')]).fetchall()
    targets={r[0]:{'id':r[0],'gene':r[1] or '', 'name':r[2] or '', 'class':target_class(r[3])}
             for r in db.execute('select id,approvedSymbol,approvedName,targetClass from read_parquet(?)',[str(root/'target.parquet')]).fetchall()}
    groups={};ids={}
    for did,name,typ,brands in drugs:
        if not name or combination(name):continue
        key=base_name(name)
        if not key:continue
        g=groups.setdefault(key,{'key':key,'names':set(),'brands':set(),'ids':set(),'types':set(),
             'targets':set(),'named_targets':set(),'mechanisms':set(),'curations':set(),'moa_groups':{},'trial':{},'fda':{}})
        g['names'].add(name);g['ids'].add(did);g['types'].add(typ or 'Unknown');ids[did]=key
        for b in brands or []:
            label=(b.get('label') or '').strip()
            if label and not re.search(r'component|\s\+\s|\sand\s',label,re.I):g['brands'].add(label)
    moas=db.execute('select chemblIds,targets,targetName,targetType,mechanismOfAction,curation,"references" from read_parquet(?)',[str(root/'drug_mechanism_of_action.parquet')]).fetchall()
    for mids,tids,tname,ttype,mechanism,curation,refs in moas:
        for key in {ids[x] for x in (mids or []) if x in ids}:
            g=groups[key];g['targets'].update(t for t in (tids or []) if t in targets)
            if not tids and tname:g['named_targets'].add((tname,ttype or ''))
            if mechanism:g['mechanisms'].add(mechanism)
            if curation:g['curations'].add(curation)
            if tname and mechanism:
                group_key=(tname,ttype or '',mechanism)
                info=g['moa_groups'].setdefault(group_key,{'targets':set(),'references':set(),'curation':set()})
                info['targets'].update(t for t in (tids or []) if t in targets)
                if curation:info['curation'].add(curation)
                for ref in refs or []:
                    for url in (ref.get('urls') or []):
                        if url.startswith(('http://','https://')):info['references'].add(url)
    sql='''select id,source,origin,clinicalStage,trialStudyType,trialStartDate,year,url,drugs,qualityControls
      from read_parquet(?) where (source='ClinicalTrials.gov' and trialStudyType='INTERVENTIONAL'
      and trialStartDate between ?::DATE and ?::DATE and len(qualityControls)=0)
      or (provider='FDA' and origin='REGULATORY_AGENCY' and clinicalStage='APPROVAL')'''
    records=db.execute(sql,[str(root/'clinical_report.parquet'),f'{a.start}-01-01',f'{a.end}-12-31']).fetchall()
    for rid,source,origin,stage,study_type,start,year,url,items,qc in records:
        # Source reports with multiple mapped drugs are not used for this single-agent view.
        if len(items or [])!=1:continue
        x=items[0];did=x.get('drugId');key=ids.get(did)
        if not key:continue
        if key in non_target and non_target[key]['category']!='conventional cytotoxic chemotherapy':
            audit['excluded_supportive_use']+=1
            if source=='ClinicalTrials.gov':decisions.append({'nct_id':rid,'drug_key':key,'source_name':x.get('drugFromSource') or '', 'decision':'excluded_supportive_use'})
            continue
        g=groups[key];record={'id':rid,'url':url or '', 'year':start.year if start else year,
                              'name':x.get('drugFromSource') or '', 'stage':stage or ''}
        if source=='ClinicalTrials.gov':
            if stage not in ('EARLY_PHASE_1','PHASE_1','PHASE_1_2','PHASE_2','PHASE_2_3','PHASE_3'):
                audit['excluded_phase_4_or_unknown']+=1;decisions.append({'nct_id':rid,'drug_key':key,'source_name':record['name'],'decision':'excluded_phase_4_or_unknown'});continue
            if not start or start>cutoff:
                audit['excluded_future_or_missing_start']+=1;decisions.append({'nct_id':rid,'drug_key':key,'source_name':record['name'],'decision':'excluded_future_or_missing_start'});continue
            study=arm_records.get(rid.lower())
            if not study:
                audit['missing_registry_arm_record']+=1;decisions.append({'nct_id':rid,'drug_key':key,'source_name':record['name'],'decision':'missing_registry_arm_record'});continue
            current_date=study['protocolSection'].get('statusModule',{}).get('startDateStruct',{}).get('date','')
            if current_date and current_date[:4]!=str(start.year):
                audit['registry_start_year_changed']+=1;decisions.append({'nct_id':rid,'drug_key':key,'source_name':record['name'],'decision':'registry_start_year_changed'});continue
            arm,reason=intervention_eligible(study,record['name'],g['names']|g['brands'],base_name)
            audit[reason]+=1
            decisions.append({'nct_id':rid,'drug_key':key,'source_name':record['name'],'decision':reason,
                              'arm_label':arm['arm_label'] if arm else '', 'intervention_name':arm['intervention_name'] if arm else '',
                              'study_url':url or ''})
            if not arm:continue
            record.update(arm)
        (g['trial'] if source=='ClinicalTrials.gov' else g['fda'])[rid]=record
    selected=[];counts=collections.Counter();
    for g in groups.values():
        years=[x['year'] for x in g['fda'].values() if x['year']]
        first_fda=min(years) if years else None
        if not g['trial'] and not (first_fda and a.start <= first_fda <= a.end):continue
        tids=g['targets']; named=g['named_targets']
        group_names={(name,typ) for name,typ,moa in g['moa_groups']}
        evidence=None
        if g['key'] in non_target:
            evidence=non_target[g['key']]
            t={'id':'non_target','gene':'','name':'Non-targeted therapy','class':'Non-targeted therapy'};status=evidence['category']
        elif g['key'] in overrides:
            evidence=overrides[g['key']]
            if evidence['ensembl_target_id'] not in targets:raise ValueError('Unknown curated target '+g['key'])
            t=targets[evidence['ensembl_target_id']];status='reviewed source-supported main target'
        elif g['key'] in named_overrides:
            evidence=named_overrides[g['key']]
            name=evidence['target_name'];kind=evidence['target_type']
            stable=hashlib.sha256((kind+'|'+name).casefold().encode('utf8')).hexdigest()[:16]
            t={'id':'named:'+stable,'gene':'','name':name,'class':kind};status='reviewed named target; see evidence'
        elif g['key'] in curated_groups:
            evidence=curated_groups[g['key']]
            genes=evidence['member_genes'].split('|')
            member_ids=sorted(tid for tid in tids if targets[tid]['gene'] in genes)
            if {targets[tid]['gene'] for tid in member_ids} != set(genes):raise ValueError('Curated group members missing from source '+g['key'])
            evidence=dict(evidence,member_target_ids=member_ids)
            name=evidence['target_name'];stable=hashlib.sha256(('FDA group|'+name).casefold().encode('utf8')).hexdigest()[:16]
            t={'id':'group:'+stable,'gene':'','name':name,'class':'Protein family / complex'};status='reviewed source-supported target group'
        elif len(tids)==1 and not named:
            t=targets[next(iter(tids))];status='single recorded target'
        elif not tids and len(named)==1:
            name,typ=next(iter(named));t={'id':'source:'+name,'gene':'','name':name,'class':'Other / unclear'};status='single recorded target'
        elif len(group_names)==1 and not named and len(tids)>1 and next(iter(group_names))[1] in ('protein family','protein complex','protein complex group'):
            name,typ=next(iter(group_names))
            moa_records=list(g['moa_groups'].values())
            stable=hashlib.sha256((typ+'|'+name).casefold().encode('utf8')).hexdigest()[:16]
            t={'id':'group:'+stable,'gene':'','name':name,'class':'Protein family / complex'}
            status='one source-recorded target family or complex'
            evidence={'mechanism':'; '.join(sorted({moa for _,_,moa in g['moa_groups']})),
                'target_type':typ,'source':'Open Targets Platform 26.12',
                'curation':sorted(set().union(*(r['curation'] for r in moa_records))),
                'member_target_ids':sorted(set().union(*(r['targets'] for r in moa_records))),
                'urls':sorted(set().union(*(r['references'] for r in moa_records)))[:10]}
        else:
            t={'id':'unclear','gene':'','name':'Unknown target','class':'Other / unclear'};status='unknown: target not established'
        trial=sorted(g['trial'].values(),key=lambda x:(x['year'] or 9999,x['id']))
        fda=sorted(g['fda'].values(),key=lambda x:(x['year'] or 9999,x['id']))
        fda_window=[x for x in fda if first_fda and a.start <= first_fda <= a.end and x['year']==first_fda]
        brands=sorted(g['brands'],key=lambda x:(len(x),x.casefold()))
        names=sorted(g['names'],key=lambda x:(len(x),x.casefold()))
        shown=brands[0] if brands else ((trial[0]['name'] if trial else '') or names[0])
        possible=[]
        if t['id']=='unclear':
            seen=set()
            for candidate in candidates.get(g['key'],[]):
                sig=(candidate['source'],candidate['target_id'])
                if sig in seen:continue
                seen.add(sig)
                possible.append({'source':candidate['source'],'target_name':candidate['target_name'],
                    'gene_symbol':candidate['gene_symbol'],'target_id':candidate['target_id'],
                    'source_role':candidate['mechanism_or_role'],'association_scope':candidate['association_scope'],
                    'source_url':candidate['source_url'] or 'https://doi.org/10.1038/s41573-026-01530-3',
                    'source_detail':candidate['source_detail'],'evidence_id':candidate['evidence_id']})
        supplier_leads=[];supplier_status='not screened in these supplier catalogs'
        if t['id']=='unclear' and g['key'] in supplier_screened:
            supplier_status='name match in supplier catalog' if supplier.get(g['key']) else 'no name match in the two screened supplier catalogs'
            for row in supplier.get(g['key'],[]):
                supplier_leads.append({k:row[k] for k in ('catalog_id','product_name','target_categories','product_url','match_method','source_id_count','product_count')})
        selected.append({'key':g['key'],'name':shown,'generic':names[0],'brands':brands,
          'source_ids':sorted(g['ids']),'category':sorted(g['types']),'target':t,
          'target_assignment':status,'target_count':len(tids)+len(named),'target_evidence':evidence,'possible_target_records':possible,'supplier_catalog_status':supplier_status,'supplier_catalog_leads':supplier_leads,
          'mechanisms':sorted(g['mechanisms']),'curation':sorted(g['curations']),
          'has_trial':bool(trial),'has_fda':bool(fda),'has_fda_window':bool(fda_window),'trial_count':len(trial),
          'first_trial_year':trial[0]['year'] if trial else None,
          'first_fda_year':fda[0]['year'] if fda else None,
          'trial_evidence':trial[:5],'fda_evidence':fda[:5], 'fda_window_evidence':fda_window[:5]})
        counts['drugs']+=1;counts['trial_drugs']+=bool(trial);counts['fda_drugs']+=bool(fda)
        counts['fda_window_drugs']+=bool(fda_window)
        counts['unclear_drugs']+=t['id']=='unclear'
        counts['non_target_drugs']+=t['id']=='non_target'
        counts['family_complex_drugs']+=t['id'].startswith('group:')
        counts['curated_target_drugs']+=status=='reviewed source-supported main target'
        counts['curated_named_drugs']+=status=='reviewed named target; see evidence'
        counts['supplier_catalog_matches']+=bool(supplier_leads)
        counts['supplier_catalog_no_match']+=t['id']=='unclear' and supplier_status=='no name match in the two screened supplier catalogs'
        counts['curated_group_drugs']+=status=='reviewed source-supported target group'
        counts['historical_candidate_drugs']+=bool(possible)
    selected.sort(key=lambda r:(r['name'].casefold(),r['key']))
    bytarget=collections.defaultdict(lambda:{'trial':set(),'fda':set(),'drugs':set(),'target':None})
    for r in selected:
        if r['target']['id'] in ('unclear','non_target'):continue
        v=bytarget[r['target']['id']];v['target']=r['target'];v['drugs'].add(r['key'])
        if r['has_trial']:v['trial'].add(r['key'])
        if r['has_fda_window']:v['fda'].add(r['key'])
    ranking=[dict(v['target'],drug_count=len(v['drugs']),trial_count=len(v['trial']),fda_count=len(v['fda'])) for v in bytarget.values()]
    ranking.sort(key=lambda r:(-r['trial_count'],-r['fda_count'],r['name']))
    meta={'source':'Open Targets Platform 26.12','retrieved_utc':manifest['retrieved_utc'],
       'trial_snapshot':'AACT archive 2026-11-03 per Open Targets documentation; registry arm details '+arm_manifest['version_after']['dataTimestamp'], 'start':a.start,'end':a.end,
       'cohort_audit':dict(audit),
       'counts':dict(counts),'target_count':len(ranking),
       'limitations':['Single recorded target is not independently established as primary; multiple or missing targets are unclear.',
         'A trial start is the study start, not necessarily the date the drug entered development.',
         'Study inclusion requires a uniquely matched intervention in a single-drug experimental arm in phase 1–3; unlinked, mixed-arm, phase 4, combination and uncertain records are excluded. A registry arm does not prove first development or exclude undisclosed background use.',
         'FDA window eligibility uses the earliest available FDA original-application record for the mapped drug in the selected window; it may not be its first ingredient approval. FDA coverage and identity mapping are incomplete.',
         'Names are simplified using a limited salt suffix list; unresolved synonyms may remain.',
         'Identified supportive and replacement uses are excluded; conventional cytotoxic chemotherapy is retained as non-targeted therapy. These ingredient-level categories are incomplete and a drug may have different uses.',
         'A single source-recorded family or complex is presented at family or complex level; this is not proof that the source identifies it as the primary target.',
         'Open Targets integrates multiple upstream sources and includes electronically inferred mechanisms.',
         'Historical exact-name target leads are unverified and excluded from rankings; reported interactions may be secondary or experimental.',
         'Selleck product matches are unverified catalog-name leads, not established mechanisms; the two downloadable libraries do not cover either supplier website exhaustively.']}
    payload={'meta':meta,'targets':ranking,'drugs':selected}
    a.output_json.parent.mkdir(parents=True,exist_ok=True)
    if a.output_decisions:
        if a.output_decisions.exists():raise FileExistsError(a.output_decisions)
        a.output_decisions.parent.mkdir(parents=True,exist_ok=True)
        trial_info={}
        for rid,source,origin,stage,study_type,start,year,url,items,qc in records:
            if source=='ClinicalTrials.gov' and len(items or [])==1:
                key=ids.get(items[0].get('drugId'))
                trial_info[(rid,key)]={'trial_start':str(start or ''),'phase':stage or '',
                                      'study_url':url or ''}
        for decision in decisions:
            decision.update(trial_info.get((decision['nct_id'],decision['drug_key']),{}))
        with a.output_decisions.open('w',encoding='utf8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=['nct_id','drug_key','source_name','trial_start','phase','decision','arm_label','intervention_name','study_url'])
            writer.writeheader();writer.writerows(decisions)
    a.output_json.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    if a.output_sqlite.exists():raise FileExistsError(a.output_sqlite)
    a.output_sqlite.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(a.output_sqlite) as out:
        out.execute('create table drug (drug_key text primary key,display_name text,generic_name text,target_id text,target_name text,target_class text,assignment text,has_trial integer,has_fda integer,trial_count integer,first_trial_year integer,first_fda_year integer,details_json text)')
        out.executemany('insert into drug values (?,?,?,?,?,?,?,?,?,?,?,?,?)',[(r['key'],r['name'],r['generic'],r['target']['id'],r['target']['name'],r['target']['class'],r['target_assignment'],r['has_trial'],r['has_fda'],r['trial_count'],r['first_trial_year'],r['first_fda_year'],json.dumps(r,ensure_ascii=False)) for r in selected])
        out.execute('create table metadata (key text primary key,value text)')
        out.execute('insert into metadata values (?,?)',('release_metadata',json.dumps(meta,ensure_ascii=False)))
        out.execute('create index drug_target_idx on drug(target_id)')
        if out.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('SQLite integrity check failed')
    print(json.dumps(meta,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
