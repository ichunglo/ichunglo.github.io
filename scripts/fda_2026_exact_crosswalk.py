"""Crosswalk 2026 FDA products to existing drug records with conservative exact names.

Only a unique, exact canonical ingredient name is designated verified at the
name-identity level. Alias-only matches remain candidates; combinations are
not split. Neither kind establishes an indication-specific target mechanism.
"""
import argparse
import csv
import sqlite3
from collections import defaultdict
from pathlib import Path

FIELDS=('event_id','drug_id','match_status','identity_basis','source_url','notes')


def normalize(value): return ' '.join((value or '').casefold().split())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--events',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    with a.events.open(encoding='utf-8-sig',newline='') as f: source=list(csv.DictReader(f))
    events={r['event_id']:r for r in source if r['review_status']=='verified' and r['include_in_annual']=='yes'}
    aliases=defaultdict(set); canonical={}
    with sqlite3.connect(a.baseline.resolve().as_uri()+'?mode=ro',uri=True) as db:
        for did,name in db.execute('select drug_id,drug_name from drugs'):
            canonical[did]=normalize(name);aliases[normalize(name)].add(did)
        for did,name in db.execute('select drug_id,alias from drug_aliases'):
            aliases[normalize(name)].add(did)
    results=[]
    for event in events.values():
        ingredient=normalize(event['active_ingredient']); ids=aliases.get(ingredient,set())
        if not ingredient or len(ids)!=1: continue
        did=next(iter(ids));exact=canonical[did]==ingredient
        results.append({'event_id':event['event_id'],'drug_id':did,'match_status':'verified' if exact else 'candidate',
          'identity_basis':('Exact FDA active ingredient equals unique existing canonical drug name' if exact else
                            'Exact FDA active ingredient equals unique existing alias; independent identity review pending'),
          'source_url':event['source_url'],
          'notes':'Name identity only; this does not verify which target mediates the approved indication.'})
    if a.out.exists(): raise FileExistsError(f'Refusing to replace existing crosswalk: {a.out}')
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(results)
    print(f"{len(results)} FDA-to-drug matches: {sum(r['match_status']=='verified' for r in results)} exact canonical, {sum(r['match_status']=='candidate' for r in results)} alias candidates")


if __name__=='__main__': main()
