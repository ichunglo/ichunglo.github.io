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

SALTS=('dihydrochloride','hydrochloride','hydrobromide','dimesylate','dimesilate','dimaleate',
       'dihydrate','trihydrate','monohydrate','hemihydrate','phosphate','phosphates','sulfate',
       'sulphate','mesylate','mesilate','besylate','maleate','fumarate','succinate','citrate',
       'acetate','tartrate','tosylate','ditosylate','sodium','potassium','calcium','magnesium',
       'disodium','dipotassium','meglumine','lactate','tromethamine','hydroxide')

# Conventional cytotoxic examples, not an exhaustive drug-class vocabulary.
NON_TARGET_CYTOTOXICS={'cisplatin','carboplatin','oxaliplatin','cyclophosphamide','ifosfamide','melphalan','busulfan','temozolomide'}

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
    p.add_argument('--start',type=int,default=2017);p.add_argument('--end',type=int,default=2026);a=p.parse_args()
    if a.output_json.exists() or a.output_sqlite.exists():raise FileExistsError('Choose new output paths; existing files are not overwritten')
    manifest=json.loads((a.input_dir/'manifest.json').read_text(encoding='utf8'))
    if manifest['release']!='26.12':raise ValueError('Unexpected Open Targets release')
    for item in manifest['files']:
        path=a.input_dir/item['file']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('Source hash mismatch '+item['dataset'])
    db=duckdb.connect();root=a.input_dir
    drugs=db.execute('select id,name,drugType,tradeNames from read_parquet(?)',[str(root/'drug_molecule.parquet')]).fetchall()
    targets={r[0]:{'id':r[0],'gene':r[1] or '', 'name':r[2] or '', 'class':target_class(r[3])}
             for r in db.execute('select id,approvedSymbol,approvedName,targetClass from read_parquet(?)',[str(root/'target.parquet')]).fetchall()}
    groups={};ids={}
    for did,name,typ,brands in drugs:
        if not name or combination(name):continue
        key=base_name(name)
        if not key:continue
        g=groups.setdefault(key,{'key':key,'names':set(),'brands':set(),'ids':set(),'types':set(),
             'targets':set(),'named_targets':set(),'mechanisms':set(),'curations':set(),'trial':{},'fda':{}})
        g['names'].add(name);g['ids'].add(did);g['types'].add(typ or 'Unknown');ids[did]=key
        for b in brands or []:
            label=(b.get('label') or '').strip()
            if label and not re.search(r'component|\s\+\s|\sand\s',label,re.I):g['brands'].add(label)
    moas=db.execute('select chemblIds,targets,targetName,targetType,mechanismOfAction,curation from read_parquet(?)',[str(root/'drug_mechanism_of_action.parquet')]).fetchall()
    for mids,tids,tname,ttype,mechanism,curation in moas:
        for key in {ids[x] for x in (mids or []) if x in ids}:
            g=groups[key];g['targets'].update(t for t in (tids or []) if t in targets)
            if not tids and tname:g['named_targets'].add((tname,ttype or ''))
            if mechanism:g['mechanisms'].add(mechanism)
            if curation:g['curations'].add(curation)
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
        g=groups[key];record={'id':rid,'url':url or '', 'year':start.year if start else year,
                              'name':x.get('drugFromSource') or '', 'stage':stage or ''}
        (g['trial'] if source=='ClinicalTrials.gov' else g['fda'])[rid]=record
    selected=[];counts=collections.Counter();
    for g in groups.values():
        if not g['trial'] and not any(a.start <= (x['year'] or 0) <= a.end for x in g['fda'].values()):continue
        tids=g['targets']; named=g['named_targets']
        if g['key'] in NON_TARGET_CYTOTOXICS:
            t={'id':'non_target','gene':'','name':'Non-target therapy','class':'Non-target therapy'};status='conventional cytotoxic therapy'
        elif len(tids)==1 and not named:
            t=targets[next(iter(tids))];status='single recorded target'
        elif not tids and len(named)==1:
            name,typ=next(iter(named));t={'id':'source:'+name,'gene':'','name':name,'class':'Other / unclear'};status='single recorded target'
        else:
            t={'id':'unclear','gene':'','name':'Unclear target','class':'Other / unclear'};status='unclear: multiple or unreported targets'
        trial=sorted(g['trial'].values(),key=lambda x:(x['year'] or 9999,x['id']))
        fda=sorted(g['fda'].values(),key=lambda x:(x['year'] or 9999,x['id']))
        fda_window=[x for x in fda if a.start <= (x['year'] or 0) <= a.end]
        brands=sorted(g['brands'],key=lambda x:(len(x),x.casefold()))
        names=sorted(g['names'],key=lambda x:(len(x),x.casefold()))
        shown=brands[0] if brands else ((trial[0]['name'] if trial else '') or names[0])
        selected.append({'key':g['key'],'name':shown,'generic':names[0],'brands':brands,
          'source_ids':sorted(g['ids']),'category':sorted(g['types']),'target':t,
          'target_assignment':status,'target_count':len(tids)+len(named),
          'mechanisms':sorted(g['mechanisms']),'curation':sorted(g['curations']),
          'has_trial':bool(trial),'has_fda':bool(fda),'has_fda_window':bool(fda_window),'trial_count':len(trial),
          'first_trial_year':trial[0]['year'] if trial else None,
          'first_fda_year':fda[0]['year'] if fda else None,
          'trial_evidence':trial[:5],'fda_evidence':fda[:5], 'fda_window_evidence':fda_window[:5]})
        counts['drugs']+=1;counts['trial_drugs']+=bool(trial);counts['fda_drugs']+=bool(fda)
        counts['fda_window_drugs']+=bool(fda_window)
        counts['unclear_drugs']+=t['id']=='unclear'
        counts['non_target_drugs']+=t['id']=='non_target'
    selected.sort(key=lambda r:(r['name'].casefold(),r['key']))
    bytarget=collections.defaultdict(lambda:{'trial':set(),'fda':set(),'drugs':set(),'target':None})
    for r in selected:
        if r['target']['id'] in ('unclear','non_target'):continue
        v=bytarget[r['target']['id']];v['target']=r['target'];v['drugs'].add(r['key'])
        if r['has_trial']:v['trial'].add(r['key'])
        if r['has_fda']:v['fda'].add(r['key'])
    ranking=[dict(v['target'],drug_count=len(v['drugs']),trial_count=len(v['trial']),fda_count=len(v['fda'])) for v in bytarget.values()]
    ranking.sort(key=lambda r:(-r['trial_count'],-r['fda_count'],r['name']))
    meta={'source':'Open Targets Platform 26.12','retrieved_utc':manifest['retrieved_utc'],
       'trial_snapshot':'AACT archive 2026-11-03 per Open Targets documentation', 'start':a.start,'end':a.end,
       'counts':dict(counts),'target_count':len(ranking),
       'limitations':['Single recorded target is not independently established as primary; multiple or missing targets are unclear.',
         'A trial start is the study start, not necessarily the date the drug entered development.',
         'Reports with multiple mapped drugs are excluded; this is not proof of monotherapy.',
         'FDA approval status uses FDA application records from all available years, while the window count uses 2017–2026 application records. Original application dates are not necessarily first ingredient approvals; approval does not verify target or indication.',
         'Names are simplified using a limited salt suffix list; unresolved synonyms may remain.',
         'A small explicit list of conventional cytotoxic drugs is labeled non-target therapy; this classification is not exhaustive.',
         'Open Targets integrates multiple upstream sources and includes electronically inferred mechanisms.']}
    payload={'meta':meta,'targets':ranking,'drugs':selected}
    a.output_json.parent.mkdir(parents=True,exist_ok=True)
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
