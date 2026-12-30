"""Export reviewed FDA product events and annual completeness to a dashboard payload."""
import argparse
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlparse


def export(annual_path, database_path, output_path, official_counts_path=None):
    annual=json.loads(annual_path.read_text(encoding='utf8'))
    with sqlite3.connect(database_path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        if db.execute('pragma integrity_check').fetchone()[0] != 'ok': raise ValueError('FDA layer failed integrity check')
        products=[dict(row) for row in db.execute('''SELECT e.event_id,e.center,e.product_name,e.active_ingredient,
            e.approval_date,e.indication,e.patient_population,
            (SELECT s.source_url FROM fda_event_source s WHERE s.event_id=e.event_id ORDER BY s.source_url LIMIT 1) AS source_url
          FROM fda_product_event e WHERE e.review_status='verified' AND e.include_in_annual='yes'
          ORDER BY e.approval_date,e.product_name''')]
    for product in products:
        if not product['source_url']: raise ValueError('Product has no FDA source: '+product['event_id'])
    for row in annual['years']:
        for center,field in [('CDER','cder_count'),('CBER','cber_count')]:
            if row[field] is not None:
                n=sum(p['center']==center and p['approval_date'][:4]==str(row['year']) for p in products)
                if row[field]!=n: raise ValueError(f"{row['year']} {center}: product count mismatch")
    if official_counts_path:
        official=json.loads(official_counts_path.read_text(encoding='utf8'))
        by_year={r['year']:r for r in official}
        if len(by_year)!=len(official): raise ValueError('Duplicate official count year')
        for row in annual['years']:
            source=by_year.get(row['year'])
            if not source: continue
            url=urlparse(source['cder_source_url'])
            if url.scheme!='https' or not (url.hostname=='fda.gov' or url.hostname.endswith('.fda.gov')):
                raise ValueError('Annual CDER count must cite an FDA source')
            count=source['cder_novel_drugs']
            if not isinstance(count,int) or isinstance(count,bool) or count<0: raise ValueError('Invalid official CDER count')
            if row['cder_count'] is not None and row['cder_count']!=count: raise ValueError('Curated CDER total conflicts with FDA annual count')
            row['cder_official_count']=count
            row['cder_count_source_url']=source['cder_source_url']
    for row in annual['years']:
        row['cber_documented_count']=sum(p['center']=='CBER' and p['approval_date'][:4]==str(row['year']) for p in products)
    annual['products']=products
    output_path.parent.mkdir(parents=True,exist_ok=True)
    output_path.write_text(json.dumps(annual,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
    print(f"Exported {len(products)} reviewed FDA product records to {output_path}")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--annual',type=Path,required=True)
    p.add_argument('--database',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--official-counts',type=Path,help='FDA-published CDER annual totals; independent of record-level completeness')
    a=p.parse_args();export(a.annual,a.database,a.out,a.official_counts)
