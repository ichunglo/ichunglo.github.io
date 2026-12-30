"""Apply reviewed ingredient-code identities, preserving target uncertainty."""
import argparse
import csv
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--crosswalk',type=Path,required=True)
    p.add_argument('--review',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    with a.review.open(encoding='utf-8-sig',newline='') as f: review=list(csv.DictReader(f))
    reviewed={r['event_id']:r for r in review}
    if len(reviewed)!=7 or any(r['proposed_crosswalk_status']!='verified' or r['match_scope']!='whole_ingredient' for r in review):
        raise ValueError('Unexpected review set')
    with a.crosswalk.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f);fields=rd.fieldnames;rows=list(rd)
    found=set()
    for row in rows:
        r=reviewed.get(row['event_id'])
        if not r:continue
        if row['match_status']!='candidate' or row['drug_id']!=r['baseline_drug_id']:
            raise ValueError('Crosswalk mismatch: '+row['event_id'])
        if not r['fda_source_url'].startswith('https://') or not r['independent_source_url'].startswith('https://'):
            raise ValueError('Source missing: '+row['event_id'])
        row.update(match_status='verified',source_url=r['fda_source_url'],
            identity_basis='FDA ingredient and reviewed development-code synonym: '+r['independent_source_url'],
            notes='Ingredient-level alias identity only; formulation/salt equivalence and target role in approved use not established.')
        found.add(row['event_id'])
    if found!=set(reviewed):raise ValueError('Missing reviewed candidates')
    with a.out.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print('Promoted seven independently supported ingredient alias identities; no target mechanism inferred.')
if __name__=='__main__':main()
