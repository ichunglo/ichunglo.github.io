"""Download the version-pinned Open Targets source tables used in this project."""
import concurrent.futures
import datetime as dt
import hashlib
import json
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/intake/opentargets-26.12'
BASE='https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/26.12/output'
NAMES=('drug_molecule','drug_mechanism_of_action','clinical_target','clinical_report','target')

def fetch(name):
    url=f'{BASE}/{name}/00000000.parquet'; path=OUT/(name+'.parquet')
    tmp=path.with_suffix('.part')
    if path.exists(): raise FileExistsError(path)
    h=hashlib.sha256(); total=0
    with requests.get(url,stream=True,timeout=(20,120)) as r:
        r.raise_for_status()
        with tmp.open('wb') as f:
            for block in r.iter_content(chunk_size=1024*1024):
                if block: f.write(block); h.update(block); total+=len(block)
        expected=r.headers.get('Content-Length')
        if expected and int(expected)!=total: raise ValueError('Length mismatch '+name)
    if total<12:raise ValueError('Unexpected small parquet '+name)
    with tmp.open('rb') as f:
        if f.read(4)!=b'PAR1':raise ValueError('Not parquet '+name)
    tmp.replace(path)
    return {'dataset':name,'url':url,'file':path.name,'bytes':total,'sha256':h.hexdigest()}

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        rows=list(pool.map(fetch,NAMES))
    manifest={'release':'26.12','retrieved_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
              'files':rows,'source':'Open Targets Platform versioned FTP','license':'See Open Targets dataset terms.'}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
    print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
