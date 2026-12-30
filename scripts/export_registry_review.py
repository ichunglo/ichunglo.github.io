"""Persist conservative registry name review as SQLite and a portable CSV."""
import argparse
import csv
import gzip
import io
import json
import sqlite3
from pathlib import Path

FIELDS = ('nct_id','drug_id','canonical_name','intervention_name','matched_alias',
          'intervention_type','classification','review_reasons','registry_page_sha256',
          'registry_url','chembl_ids','chembl_preferred_names','chembl_page_urls','chembl_retrieved_utc')


def main():
    p=argparse.ArgumentParser(); p.add_argument('--input',type=Path,required=True)
    p.add_argument('--sqlite',type=Path,required=True); p.add_argument('--csv-gz',type=Path,required=True)
    a=p.parse_args()
    if a.sqlite.exists() or a.csv_gz.exists(): raise FileExistsError('Choose new output files')
    a.sqlite.parent.mkdir(parents=True,exist_ok=True); a.csv_gz.parent.mkdir(parents=True,exist_ok=True)
    with a.input.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    if len(rows)!=15771: raise ValueError('Unexpected review input size')
    with sqlite3.connect(a.sqlite) as db:
        db.execute('CREATE TABLE registry_name_review ('+','.join('"'+x+'" TEXT NOT NULL' for x in FIELDS)+')')
        db.executemany('INSERT INTO registry_name_review VALUES ('+','.join('?' for _ in FIELDS)+')',[[r[x] for x in FIELDS] for r in rows])
        db.execute('CREATE INDEX registry_review_nct ON registry_name_review(nct_id)')
        db.execute('CREATE INDEX registry_review_drug ON registry_name_review(drug_id)')
        db.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        db.execute('INSERT INTO metadata VALUES (?,?)',('scope','Name corroboration only; not verified target, trial role, indication or product identity.'))
        if db.execute('pragma integrity_check').fetchone()[0]!='ok': raise ValueError('Integrity check failed')
    with a.csv_gz.open('wb') as raw:
        with gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as gz:
            with io.TextIOWrapper(gz,encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction='ignore');w.writeheader();w.writerows(rows)
    print(json.dumps({'rows':len(rows),'sqlite':str(a.sqlite),'portable_csv':str(a.csv_gz)}))


if __name__=='__main__': main()
