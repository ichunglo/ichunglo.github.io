"""Create one traceable analysis snapshot without overwriting its source layers."""
import argparse
import collections
import copy
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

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
    'andexanet alfa': ('https://www.fda.gov/media/113279/download',
                    'FDA describes its main reversal effect as binding anticoagulant drugs; TFPI binding is another observed effect, not an established primary protein target.'),
    'apadamtase alfa': ('https://www.fda.gov/media/174318/download',
                    'FDA describes supplying recombinant ADAMTS13, not evidence that ADAMTS13 is its binding target; the approved product contains two variants.'),
    'nadofaragene firadenovec': ('https://www.fda.gov/media/164029/download',
                    'FDA describes delivery of an interferon-alfa-2b gene; the supplied protein is not itself an established drug-binding target.'),
    'pidilizumab': ('https://www.epo.org/boards-of-appeal/decisions/pdf/t241433eu1.pdf',
                    'Conflicting source claims concerning PD-1 and DLL1 make the primary target disputed.'),
    'cannabidiol': ('https://www.accessdata.fda.gov/drugsatfda_docs/label/2026/210365s024s029s030lbl.pdf',
                    'FDA states the precise mechanisms of its antiseizure effect are unknown.'),
}
REPLACEMENT_THERAPIES = {
    'valoctocogene roxaparvovec': ('Gene replacement therapy','F8','https://www.fda.gov/media/169937/download',
        'FDA describes factor VIII gene replacement; the previously assigned F9 is not the supplied gene.'),
    'efanesoctocog alfa': ('Protein replacement therapy','F8','https://www.fda.gov/vaccines-blood-biologics/altuviiio',
        'FDA describes a recombinant factor VIII replacement protein.'),
    'turoctocog alfa': ('Protein replacement therapy','F8','https://www.fda.gov/media/103276/download',
        'FDA describes a recombinant factor VIII replacement protein.'),
    'albutrepenonacog alfa': ('Protein replacement therapy','F9','https://www.fda.gov/media/113210/download',
        'FDA describes a recombinant factor IX replacement protein.'),
    'nonacog beta pegol': ('Protein replacement therapy','F9','https://www.fda.gov/media/105612/download',
        'FDA describes a recombinant factor IX replacement protein.'),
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
        'historical_alias_screen': DATA/'unified-landscape/historical-alias-screen.csv',
        'top_target_group_decisions': DATA/'unified-landscape/top-target-group-decisions.csv',
        'top_target_review_group_decisions': DATA/'unified-landscape/top-target-review-group-decisions.csv',
        'fda_earlier_moiety_decisions': DATA/'unified-landscape/fda-earlier-moiety-decisions.csv',
        'fda_verified_additions': DATA/'unified-landscape/fda-verified-additions.csv',
        'fda_2026_approval_indications': DATA/'unified-landscape/fda-2026-approval-indications.csv',
        'fda_all_years_confirmed': DATA/'unified-landscape/fda-all-years-confirmed.csv',
        'fda_salt_identity_merges': DATA/'unified-landscape/fda-salt-identity-merges.csv',
    }
    base = load(inputs['open_targets_cohort']); history = load(inputs['historical_combined'])
    additions = load(inputs['historical_enrichment'])['drugs']
    base['drugs'].extend(additions)
    historical_indications = {d['id']:d.get('indications',[]) for d in load(inputs['historical_indications'])['drugs']}
    decisions = {r['drug_id']: r for r in rows(inputs['fda_review_decisions'])}
    indications = collections.defaultdict(list)
    for row in rows(inputs['fda_indications']): indications[row['drug_id']].append(row)
    fda_2026_indications={r['drug_key']:r for r in rows(inputs['fda_2026_approval_indications'])}
    if len(fda_2026_indications)!=len(rows(inputs['fda_2026_approval_indications'])):raise ValueError('Duplicate FDA indication')
    fda_additions={r['drug_key']:r for r in rows(inputs['fda_verified_additions'])}
    if len(fda_additions)!=len(rows(inputs['fda_verified_additions'])):raise ValueError('Duplicate FDA addition')
    all_years_rows=rows(inputs['fda_all_years_confirmed'])
    all_years_confirmed={r['drug_key']:r for r in all_years_rows}
    if len(all_years_confirmed)!=len(all_years_rows):raise ValueError('Duplicate all-years FDA match')
    salt_merges=rows(inputs['fda_salt_identity_merges'])
    if len({r['canonical_key'] for r in salt_merges})!=len(salt_merges) or len({r['duplicate_key'] for r in salt_merges})!=len(salt_merges):raise ValueError('Duplicate salt identity decision')
    group_rows=rows(inputs['top_target_group_decisions'])+rows(inputs['top_target_review_group_decisions'])
    audited_groups={r['drug_key']:r for r in group_rows}
    if len(audited_groups)!=len(group_rows):raise ValueError('Duplicate audited drug')
    moiety_rows=rows(inputs['fda_earlier_moiety_decisions'])
    moiety_decisions={r['drug_key']:r for r in moiety_rows}
    if len(moiety_decisions)!=len(moiety_rows):raise ValueError('Duplicate FDA date decision')
    alias_candidates=collections.defaultdict(list)
    for r in rows(inputs['historical_alias_screen']):
        if r['decision']=='unique ChEMBL alias and concordant target; candidate':
            alias_candidates[r['drug_key']].append({'historical_id':r['historical_id'], 'name':r['historical_name'],
                'chembl_id':r['chembl_ids'], 'concordant_genes':r['concordant_historical_genes']})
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
        if key=='botulinum toxin type a':
            d['source_reported_name']=d['name']
            d['name']='Botulinum toxin type A (product unspecified)'
            d['identity_note']='The source reported a brand, but the saved trial descriptions use a broad toxin name and do not establish that every study used that specific product.'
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
                              'original_target':original,
                              'additional_historical_alias_candidates':alias_candidates.get(key,[])}
        summary['historical_alias_candidate_records']+=len(alias_candidates.get(key,[]))
        summary['drugs_with_additional_alias_candidates']+=bool(alias_candidates.get(key,[]))
        summary['historical_matched_drugs']+=bool(match)
        summary['concordant_target_candidates']+=bool(concordant)
        summary['conflicting_primary_assertions']+=bool(conflicts)
        reason='retain Open Targets/source-curated assignment; historical assertions preserved'
        if key in audited_groups:
            evidence=audited_groups[key]; name=evidence['target_name']
            stable=hashlib.sha256(('FDA group|'+name).casefold().encode('utf8')).hexdigest()[:16]
            d['target']={'id':'group:'+stable,'gene':'','name':name,'class':'Protein family / complex'}
            d['target_assignment']='reviewed source-supported target group'
            d['target_evidence']=evidence
            reason='audited main target group supported by FDA label or primary study'
            summary['audited_target_groups']+=1
        elif key in CORRECTIONS:
            gene,url,note=CORRECTIONS[key]
            d['target']={'id':'ENSG00000122194','gene':gene,'name':'plasminogen','class':'Other enzymes'}
            d['target_assignment']='regulator-supported target'
            d['target_evidence']={'source_url':url,'evidence':note}
            reason='regulatory mechanism evidence preferred over a source self-target'
            summary['regulatory_target_corrections']+=1
        elif key in UNCLEAR:
            url,note=UNCLEAR[key]
            d['target']={'id':'unclear','gene':'','name':'Unknown target','class':'Other / unclear'}
            d['target_assignment']='therapeutic primary target unclear or disputed'
            d['target_evidence']={'source_url':url,'evidence':note}
            reason='primary target unclear or disputed in evidence; held from target charts'
            summary['regulatory_unknown_corrections']+=1
        elif key in REPLACEMENT_THERAPIES:
            name,gene,source_url,note=REPLACEMENT_THERAPIES[key]
            d['target']={'id':'non_target','gene':'','name':name,'class':'Other / unclear'}
            d['target_assignment']='replacement therapy, not a drug-binding target'
            d['target_evidence']={'source_url':source_url,'evidence':note+' The supplied protein is not itself an established drug-binding target.',
                'supplied_gene':gene}
            reason='FDA identifies replacement therapy rather than the previously assigned target'
            summary['regulatory_replacement_corrections']+=1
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
        if key in fda_additions:
            event=fda_additions[key]
            if event['drug_generic'].casefold().strip()!=d['generic'].casefold().strip() or event['fda_ingredient'].casefold().strip()!=d['generic'].casefold().strip():raise ValueError('FDA ingredient identity mismatch '+key)
            date=dt.date.fromisoformat(event['approval_date']).isoformat();yr=int(date[:4])
            if not event['source_url'].startswith('https://www.fda.gov/') or not (base['meta']['start']<=yr<=base['meta']['end']):raise ValueError('Invalid FDA addition '+key)
            if d.get('first_fda_year') is not None and d['first_fda_year']<yr:raise ValueError('Earlier FDA record needs review '+key)
            evidence={'id':event['event_id'],'year':yr,'date':date,'url':event['source_url'],'name':event['fda_ingredient'],'stage':'APPROVAL','source_center':event['center']}
            d['fda_evidence']=[evidence]+d['fda_evidence'];d['fda_window_evidence']=[evidence]+d['fda_window_evidence']
            d['has_fda']=True;d['has_fda_window']=True;d['first_fda_year']=yr
            if event['fda_product'] not in d['brands']:d['brands'].append(event['fda_product'])
            d['name']=event['fda_product']
            if key in fda_2026_indications:
                indication=fda_2026_indications[key]
                if indication['source_url']!=event['source_url']:raise ValueError('FDA indication source mismatch '+key)
                d['fda_reported_indication']={'name':indication['indication_at_approval'],'date':date,'source_url':indication['source_url'],'basis':'FDA summary of use at approval'}
                summary['fda_2026_approval_indications']+=1
            summary['fda_verified_product_additions']+=1
        if key in moiety_decisions:
            review=moiety_decisions[key]; date=dt.date.fromisoformat(review['related_application_approval_date']).isoformat(); yr=int(date[:4])
            if yr!=int(review['proposed_moiety_year']) or not review['evidence_url'].startswith('https://api.fda.gov/'):raise ValueError('Invalid FDA moiety review '+key)
            if d.get('first_fda_year') is not None and yr>d['first_fda_year']:raise ValueError('Reviewed date is later than existing date '+key)
            d['fda_date_review']={'previous_first_fda_year':d.get('first_fda_year'),'scope':'active moiety; FDA product dates can differ','review':review}
            d['fda_evidence'].insert(0,{'id':review['related_application'],'year':yr,'date':date,'url':review['evidence_url'],'name':review['related_ingredient'],'stage':'APPROVAL'})
            d['has_fda']=True;d['first_fda_year']=yr;d['has_fda_window']=base['meta']['start']<=yr<=base['meta']['end']
            if not d['has_fda_window']:d['fda_window_evidence']=[]
            if key=='trametinib' and not d['fda_verified_indication']:
                d['fda_verified_indication']={'name':'Unresectable or metastatic melanoma with a BRAF V600E or V600K mutation',
                    'date':'2013-05-29','population':'BRAF inhibitor treatment-naive; mutation detected by an FDA-approved test',
                    'label_url':'https://www.accessdata.fda.gov/drugsatfda_docs/label/2013/204114s000lbl.pdf',
                    'approval_source_url':'https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/204114Orig1s000Approv.pdf',
                    'application_number':'NDA204114'}
            summary['fda_earlier_moiety_corrections']+=1
        if key in all_years_confirmed:
            review=all_years_confirmed[key]
            if d['has_fda']:raise ValueError('All-years FDA match already has FDA evidence: '+key)
            if review['generic'].strip().casefold()!=d['generic'].strip().casefold() or set(review['source_ids'].split('|'))!=set(d['source_ids']):
                raise ValueError('All-years FDA identity mismatch: '+key)
            parsed=urlsplit(review['source_url'])
            if parsed.scheme!='https' or not (parsed.hostname=='fda.gov' or (parsed.hostname or '').endswith('.fda.gov')):
                raise ValueError('All-years FDA evidence must link to FDA: '+key)
            additional=review.get('additional_source_url','')
            if additional:
                alt=urlsplit(additional)
                if alt.scheme!='https' or not (alt.hostname=='fda.gov' or (alt.hostname or '').endswith('.fda.gov')):
                    raise ValueError('Additional evidence must link to FDA: '+key)
            date=dt.date.fromisoformat(review['approval_date']).isoformat();yr=int(date[:4])
            if date>'2026-12-29':raise ValueError('FDA evidence after dataset cutoff: '+key)
            evidence={'id':review['application'],'year':yr,'date':date,'url':review['source_url'],
                      'name':review.get('fda_name') or review['generic'],'stage':'APPROVAL',
                      'identity_note':review['identity_note'],'additional_source_url':additional}
            d['fda_evidence'].insert(0,evidence)
            d['first_fda_year']=yr;d['has_fda']=True;d['has_fda_window']=base['meta']['start']<=yr<=base['meta']['end']
            if review.get('approval_status'):
                d['fda_approval_status']=review['approval_status']
                d['fda_status_date']=review.get('status_date','')
            if d['has_fda_window']:d['fda_window_evidence'].insert(0,evidence)
            if review['product']:
                if review['product'] not in d['brands']:d['brands'].append(review['product'])
                d['name']=review['product']
            summary['fda_all_years_confirmed']+=1
        # Retain the prior catalog's directly FDA-linked indications as source
        # records without changing approval status or implying they were reviewed.
        d['fda_catalog_indications']=[r for r in historical_indications.get(match['id'],[])
            if r.get('url','').startswith('https://www.accessdata.fda.gov/')] if match else []
        summary['fda_catalog_indication_matches']+=bool(d['fda_catalog_indications'])
        d['website_included']=d['target']['id'] not in ('unclear','non_target')
        summary['website_drugs']+=d['website_included']
        summary['website_trial_drugs']+=d['website_included'] and d['has_trial']
        summary['website_fda_drugs']+=d['website_included'] and d['has_fda'] and d['first_fda_year']<=base['meta']['end']
        summary['website_fda_window_drugs']+=d['website_included'] and d['has_fda_window']
        audit.append({'drug_key':key,'historical_drug_id':match['id'] if match else '',
                      'match_status':match_status,
                      'original_target_id':original['id'],'selected_target_id':d['target']['id'],
                      'historical_relationships':len(historical),'concordant_gene_assertions':len(concordant),
                      'conflicting_primary_assertions':len(conflicts),'verified_fda_indication':bool(verified),
                      'website_included':d['website_included'],'decision_reason':reason})
        result.append(d)
    # Consolidate explicitly reviewed salt/active-moiety pairs, retaining the
    # original duplicate rows and source identifiers for a traceable audit.
    by_key={d['key']:d for d in result}; audit_by_key={r['drug_key']:r for r in audit}
    for merge in salt_merges:
        primary=by_key[merge['canonical_key']];duplicate=by_key[merge['duplicate_key']]
        if primary['has_fda'] or not duplicate['has_fda']:
            raise ValueError('Salt merge requires an unmatched parent and an FDA-backed salt: '+merge['canonical_key'])
        if primary['target']['id']!=duplicate['target']['id']:
            raise ValueError('Salt merge target conflict: '+merge['canonical_key'])
        date=dt.date.fromisoformat(merge['approval_date']).isoformat();yr=int(date[:4])
        if duplicate['first_fda_year']!=yr:raise ValueError('Salt merge approval-year conflict: '+merge['canonical_key'])
        if duplicate['has_trial']:
            # Only combine study counts when both stored lists are complete;
            # otherwise distinct studies cannot be established from the snapshot.
            if primary['trial_count']!=len(primary['trial_evidence']) or duplicate['trial_count']!=len(duplicate['trial_evidence']):
                raise ValueError('Incomplete trial evidence for salt merge: '+merge['canonical_key'])
            studies={x['id']:copy.deepcopy(x) for x in primary['trial_evidence']+duplicate['trial_evidence']}
            primary['trial_evidence']=sorted(studies.values(),key=lambda x:(x.get('year') or 9999,x['id']))
            primary['trial_count']=len(studies);primary['has_trial']=bool(studies)
            primary['first_trial_year']=min((x['year'] for x in studies.values() if x.get('year')),default=None)
        for field in ('identity_url','approval_url'):
            parsed=urlsplit(merge[field])
            if parsed.scheme!='https' or not (parsed.hostname=='fda.gov' or (parsed.hostname or '').endswith('.fda.gov')):
                raise ValueError('Salt merge evidence must be FDA: '+merge['canonical_key'])
        evidence={'id':merge['fda_application'],'year':yr,'date':date,'url':merge['approval_url'],
                  'name':merge['fda_ingredient'],'stage':'APPROVAL','identity_note':merge['note'],
                  'additional_source_url':merge['additional_source_url'] or merge['identity_url']}
        primary['fda_evidence']=[evidence]+copy.deepcopy(duplicate['fda_evidence'])
        primary['first_fda_year']=yr;primary['has_fda']=True;primary['has_fda_window']=base['meta']['start']<=yr<=base['meta']['end']
        primary['fda_window_evidence']=[evidence]+copy.deepcopy(duplicate['fda_window_evidence']) if primary['has_fda_window'] else []
        if not primary.get('fda_verified_indication') and duplicate.get('fda_verified_indication'):
            primary['fda_verified_indication']=copy.deepcopy(duplicate['fda_verified_indication'])
        primary['fda_catalog_indications']+=copy.deepcopy(duplicate['fda_catalog_indications'])
        primary['brands']=list(dict.fromkeys([merge['product']]+primary['brands']+duplicate['brands']))
        primary['name']=merge['product']
        primary['merged_source_records']=[{'drug_key':duplicate['key'],'source_ids':duplicate['source_ids'],'identity_url':merge['identity_url']}]
        duplicate['website_included']=False;duplicate['merged_into']=primary['key']
        audit_by_key[duplicate['key']]['website_included']=False
        audit_by_key[duplicate['key']]['decision_reason']='salt identity merged into '+primary['key']+'; original source record retained'
        audit_by_key[primary['key']]['decision_reason']+='; consolidated FDA salt '+duplicate['key']
        summary['fda_salt_pairs_merged']+=1
    summary['website_drugs']=sum(d['website_included'] for d in result)
    summary['website_trial_drugs']=sum(d['website_included'] and d['has_trial'] for d in result)
    summary['website_fda_drugs']=sum(d['website_included'] and d['has_fda'] and d['first_fda_year']<=base['meta']['end'] for d in result)
    summary['website_fda_window_drugs']=sum(d['website_included'] and d['has_fda_window'] for d in result)
    grouped=collections.defaultdict(lambda:{'trial':set(),'fda':set(),'fda_window':set(),'drugs':set(),'target':None})
    for d in result:
        if not d['website_included']: continue
        g=grouped[d['target']['id']];g['target']=d['target'];g['drugs'].add(d['key'])
        if d['has_trial']:g['trial'].add(d['key'])
        if d['has_fda'] and d['first_fda_year']<=base['meta']['end']:g['fda'].add(d['key'])
        if d['has_fda_window']:g['fda_window'].add(d['key'])
    targets=[dict(g['target'],drug_count=len(g['drugs']),trial_count=len(g['trial']),fda_count=len(g['fda']),fda_window_count=len(g['fda_window'])) for g in grouped.values()]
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
    # Git checkouts may use CRLF on Windows and LF on other platforms.
    # Hash the same logical UTF-8 text with normalized line endings everywhere.
    manifest={'version':'1','hash_normalization':'UTF-8 text bytes with CRLF normalized to LF','input_sha256':{key:hashlib.sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for key,path in inputs.items()},
              'input_paths':{key:str(path.relative_to(ROOT)).replace('\\','/') for key,path in inputs.items()},
              'historical_relationships_preserved_in_source':len(history['links']),
              'historical_drugs_preserved_in_source':len(history['drugs']),
              'counts':dict(summary),'policy':meta['source_policy']}
    args.output_manifest.parent.mkdir(parents=True,exist_ok=True)
    args.output_manifest.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(json.dumps(manifest,indent=2,ensure_ascii=False))

if __name__ == '__main__': main()
