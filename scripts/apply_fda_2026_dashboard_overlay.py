"""Apply FDA name-identity matches to a separate public dashboard payload.

The FDA source establishes product approval, not that every source-reported
target mediates the approved indication. The source payload and v6 database
are read only, and candidate alias matches are never promoted automatically.
"""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',type=Path,required=True)
    p.add_argument('--fda',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    data=json.loads(a.base.read_text(encoding='utf8'));drugs={d['id']:d for d in data['drugs']}
    with sqlite3.connect(a.fda.resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        if db.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('FDA layer integrity failed')
        rows=db.execute('''select x.drug_id,e.event_id,e.product_name,e.active_ingredient,e.approval_date,e.indication,
            (select s.source_url from fda_event_source s where s.event_id=e.event_id order by s.source_url limit 1) as source_url
          from fda_drug_crosswalk x join fda_product_event e on e.event_id=x.event_id
          where x.match_status='verified' and e.review_status='verified' and e.include_in_annual='yes' ''').fetchall()
    changed=set();new_approvals=0
    for row in rows:
        if row['drug_id'] not in drugs:raise ValueError('FDA crosswalk drug missing from dashboard payload')
        drug=drugs[row['drug_id']];new_approvals+=not drug['approved'];drug['approved']=True;drug['fda']=True
        drug.setdefault('fda_2026',[]).append({k:row[k] for k in ('event_id','product_name','active_ingredient','approval_date','indication','source_url')})
        changed.add(row['drug_id'])
    for link in data['links']:
        if link['d'] in changed:link['clinical']=True
    data['meta']['fda_2026_overlay']={'drug_count':len(changed),'newly_approved_in_view':new_approvals,
        'fda_layer_sha256':hashlib.sha256(a.fda.read_bytes()).hexdigest(),
        'note':'FDA ingredient-name matches include exact canonical names and source-reviewed development-code aliases; target relevance for the approved indication is not necessarily verified.'}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    print(json.dumps(data['meta']['fda_2026_overlay']))


if __name__=='__main__':main()
