"""Create one traceable analysis snapshot without overwriting its source layers."""
import argparse
import collections
import copy
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
PAPER = 'https://doi.org/10.1038/s41573-026-01530-3'
TTD = 'https://ttd.idrblab.cn/full-data-download'

# Direct FDA prescribing information outranks source-assigned target records.
# Plasminogen is the substrate, not the therapeutic protein PLAT itself.
CORRECTIONS = {
    'alteplase': ('PLG', 'https://www.accessdata.fda.gov/drugsatfda_docs/label/2022/103172s5268lbl.pdf',
                  'FDA describes alteplase converting plasminogen to plasmin.'),
    'tenecteplase': ('PLG', 'https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/103909s5197lbl.pdf',
                     'FDA describes tenecteplase converting plasminogen to plasmin.'),
    'reteplase': ('PLG', 'https://www.ema.europa.eu/en/documents/product-information/rapilysin-epar-product-information_en.pdf',
                  'Regulator product information describes reteplase converting plasminogen to plasmin.'),
}
UNCLEAR = {
    'cannabidiol': ('https://www.accessdata.fda.gov/drugsatfda_docs/label/2026/210365s024s029s030lbl.pdf',
                    'FDA states the precise mechanisms of its antiseizure effect are unknown.'),
}

def load(path):
    return json.loads(path.read_text(encoding='utf8'))

def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))

def write_csv(path, columns, data):
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader(); writer.writerows(data)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-json', type=Path, required=True)
    parser.add_argument('--output-audit', type=Path, required=True)
    parser.add_argument('--output-crosswalk', type=Path, required=True)
    parser.add_argument('--output-manifest', type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output_json, args.output_audit, args.output_crosswalk, args.output_manifest):
        if path.exists(): raise FileExistsError(path)
    inputs = {
        'open_targets_cohort': DATA/'generated/opentargets-single-agent-2026.json',
        'historical_combined': DATA/'generated/audited-landscape-fda2026.json',
        'historical_indications': DATA/'generated/blog-target-analysis.json',
        'historical_enrichment': DATA/'unified-landscape/historical-enrichment.json',
        'fda_indications': DATA/'curated/fda-approved-indications.csv',
        'fda_review_decisions': DATA/'curated/fda-review-decisions.csv',
    }
    base = load(inputs['open_targets_cohort']); history = load(inputs['historical_combined'])
    additions = load(inputs['historical_enrichment'])['drugs']
    base['drugs'].extend(additions)
    historical_indications = {d['id']:d.get('indications',[]) for d in load(inputs['historical_indications'])['drugs']}
    decisions = {r['drug_id']: r for r in rows(inputs['fda_review_decisions'])}
    indications = collections.defaultdict(list)
    for row in rows(inputs['fda_indications']): indications[row['drug_id']].append(row)
    hnames = collections.defaultdict(list); onames = collections.defaultdict(list)
    for drug in history['drugs']: hnames[drug['name'].strip().casefold()].append(drug)
    for drug in base['drugs']: onames[drug['key']].append(drug)
    historical_by_id={drug['id']:drug for drug in history['drugs']}
    additions_by_historical={drug['_historical_id']:drug for drug in additions}
    htargets = {t['id']:t for t in history['targets']}
    hlinks = collections.defaultdict(list)
    for link in history['links']: hlinks[link['d']].append(link)
    crosswalk=[]
    for h in history['drugs']:
        name=h['name'].strip().casefold(); ot=onames.get(name,[])
        added=additions_by_historical.get(h['id'])
        match = len(hnames[name])==1 and len(ot)==1
        crosswalk.append({'historical_drug_id':h['id'], 'historical_name':h['name'],
                          'open_targets_key':added['key'] if added else ot[0]['key'] if match else '',
                          'match_status':'unique ChEMBL identifier and registry arm' if added else 'unique exact canonical name; candidate' if match else 'unmatched or ambiguous',
                          'source_links':len(hlinks[h['id']])})
    result=[]; audit=[]; summary=collections.Counter()
    for source in base['drugs']:
        d=copy.deepcopy(source); original=copy.deepcopy(d['target']); key=d['key']
        matches=hnames.get(key,[])
        match=historical_by_id.get(d.get('_historical_id')) if d.get('_historical_id') else (matches[0] if len(matches)==1 and len(onames[key])==1 else None)
        match_status='unique ChEMBL identifier and registry arm' if d.get('_historical_id') else 'unique exact canonical name; candidate' if match else 'none'
        historical=hlinks[match['id']] if match else []
        genes={x.strip().upper() for x in (d['target'].get('gene') or '').split('|') if x.strip()}
        concordant=[]; conflicts=[]
        for link in historical:
            target=htargets.get(link['t'],{}); gene=(target.get('gene') or '').strip().upper()
            if gene and gene in genes: concordant.append(link)
            elif link.get('primary') and gene and genes and gene not in genes: conflicts.append(link)
        d['unified_sources']={'historical_drug_id':match['id'] if match else None,
                              'identity_match':match_status,
                              'historical_relationship_count':len(historical),
                              'concordant_gene_relationship_count':len(concordant),
                              'conflicting_primary_assertion_count':len(conflicts),
                              'original_target':original}
        summary['historical_matched_drugs']+=bool(match)
        summary['concordant_target_candidates']+=bool(concordant)
        summary['conflicting_primary_assertions']+=bool(conflicts)
        reason='retain Open Targets/source-curated assignment; historical assertions preserved'
        if key in CORRECTIONS:
            gene,url,note=CORRECTIONS[key]
            d['target']={'id':'ENSG00000122194','gene':gene,'name':'plasminogen','class':'Other enzymes'}
            d['target_assignment']='regulator-supported target'
            d['target_evidence']={'source_url':url,'evidence':note}
            reason='regulatory mechanism evidence preferred over a source self-target'
            summary['regulatory_target_corrections']+=1
        elif key in UNCLEAR:
            url,note=UNCLEAR[key]
            d['target']={'id':'unclear','gene':'','name':'Unknown target','class':'Other / unclear'}
            d['target_assignment']='therapeutic target unclear in FDA label'
            d['target_evidence']={'source_url':url,'evidence':note}
            reason='FDA describes therapeutic mechanism as unknown; held from target charts'
            summary['regulatory_unknown_corrections']+=1
        verified=[]
        if match and decisions.get(match['id'],{}).get('review_status')=='verified_primary_indication':
            verified=[r for r in indications.get(match['id'],[]) if r['approval_date'] and r['approval_source_url'].startswith('https://www.accessdata.fda.gov/')]
        if verified:
            first=min(verified,key=lambda r:r['approval_date'])
            d['fda_verified_indication']={'name':first['indication'],'date':first['approval_date'],
                'population':first['qualifying_population'],'label_url':first['label_url'],
                'approval_source_url':first['approval_source_url'],'application_number':first['application_number']}
            yr=int(first['approval_date'][:4]); d['first_fda_year']=yr
            d['has_fda']=True; d['has_fda_window']=base['meta']['start']<=yr<=base['meta']['end']
            summary['verified_fda_indication_matches']+=1
        else: d['fda_verified_indication']=None
        # Retain the prior catalog's directly FDA-linked indications as source
        # records without changing approval status or implying they were reviewed.
        d['fda_catalog_indications']=[r for r in historical_indications.get(match['id'],[])
            if r.get('url','').startswith('https://www.accessdata.fda.gov/')] if match else []
        summary['fda_catalog_indication_matches']+=bool(d['fda_catalog_indications'])
        d['website_included']=d['target']['id'] not in ('unclear','non_target')
        summary['website_drugs']+=d['website_included']
        summary['website_trial_drugs']+=d['website_included'] and d['has_trial']
        summary['website_fda_drugs']+=d['website_included'] and d['has_fda_window']
        audit.append({'drug_key':key,'historical_drug_id':match['id'] if match else '',
                      'match_status':match_status,
                      'original_target_id':original['id'],'selected_target_id':d['target']['id'],
                      'historical_relationships':len(historical),'concordant_gene_assertions':len(concordant),
                      'conflicting_primary_assertions':len(conflicts),'verified_fda_indication':bool(verified),
                      'website_included':d['website_included'],'decision_reason':reason})
        result.append(d)
    grouped=collections.defaultdict(lambda:{'trial':set(),'fda':set(),'drugs':set(),'target':None})
    for d in result:
        if not d['website_included']: continue
        g=grouped[d['target']['id']];g['target']=d['target'];g['drugs'].add(d['key'])
        if d['has_trial']:g['trial'].add(d['key'])
        if d['has_fda_window']:g['fda'].add(d['key'])
    targets=[dict(g['target'],drug_count=len(g['drugs']),trial_count=len(g['trial']),fda_count=len(g['fda'])) for g in grouped.values()]
    targets.sort(key=lambda t:(-t['trial_count'],-t['fda_count'],t['name']))
    summary['historical_records_added']=len(additions)
    meta={'start':base['meta']['start'],'end':base['meta']['end'],
          'trial_snapshot':base['meta']['trial_snapshot'],'counts':dict(summary),
          'source_policy':'Regulatory mechanism evidence > existing source-reviewed assignment > Open Targets source assignment; historical exact-name matches are provenance candidates, not independently verified identities.',
          'limitations':base['meta']['limitations'],
          'sources':['Open Targets Platform 26.12','ClinicalTrials.gov','FDA Drugs@FDA and FDA labels',
                     'The evolving landscape of drug targets','Therapeutic Target Database 2024','UniProt classification']}
    payload={'meta':meta,'targets':targets,'drugs':result}
    args.output_json.parent.mkdir(parents=True,exist_ok=True)
    args.output_json.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    write_csv(args.output_audit,['drug_key','historical_drug_id','match_status','original_target_id','selected_target_id',
              'historical_relationships','concordant_gene_assertions','conflicting_primary_assertions',
              'verified_fda_indication','website_included','decision_reason'],audit)
    write_csv(args.output_crosswalk,['historical_drug_id','historical_name','open_targets_key','match_status','source_links'],crosswalk)
    manifest={'version':'1','input_sha256':{key:hashlib.sha256(path.read_bytes()).hexdigest() for key,path in inputs.items()},
              'input_paths':{key:str(path.relative_to(ROOT)).replace('\\','/') for key,path in inputs.items()},
              'historical_relationships_preserved_in_source':len(history['links']),
              'historical_drugs_preserved_in_source':len(history['drugs']),
              'counts':dict(summary),'policy':meta['source_policy']}
    args.output_manifest.parent.mkdir(parents=True,exist_ok=True)
    args.output_manifest.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(json.dumps(manifest,indent=2,ensure_ascii=False))

if __name__ == '__main__': main()
