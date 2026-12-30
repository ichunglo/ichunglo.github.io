"""Find review leads from two downloaded Selleck catalog workbooks; do not infer mechanisms."""
import argparse,csv,json,re,hashlib
from collections import defaultdict
from pathlib import Path
import openpyxl

def normal(s): return re.sub(r'\s+',' ',str(s or '').strip().casefold())

def main():
 p=argparse.ArgumentParser();p.add_argument('--input-json',type=Path,required=True);p.add_argument('--catalog-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 if a.out.exists():raise FileExistsError(a.out)
 source=json.loads((a.catalog_dir/'manifest.json').read_text(encoding='utf8'));index=defaultdict(dict)
 for item in source['files']:
  file=a.catalog_dir/item['file'];sha=hashlib.sha256(file.read_bytes()).hexdigest()
  if sha!=item['sha256']:raise ValueError('Catalog checksum mismatch '+str(file))
  book=openpyxl.load_workbook(file,read_only=True,data_only=True)
  for sheet in book.worksheets:
   it=iter(sheet.values);header=next(it,None)
   if not header or not {'Cat','Name','Target','URL'}.issubset(set(header)):continue
   h={v:i for i,v in enumerate(header) if v is not None}
   for row in it:
    def get(n):return row[h[n]] if h[n]<len(row) else None
    name,cat=get('Name'),get('Cat')
    if not name or not cat:continue
    rec={'catalog_id':str(cat),'product_name':str(name),'target_categories':str(get('Target') or ''),'product_url':str(get('URL') or ''),'library_url':item['url'],'library_sha256':sha}
    for val,method in [(normal(name),'exact product name'),(normal(re.sub(r'\s*\([^()]+\)\s*$','',str(name))),'product name without trailing parenthetical')]:
     if not val:continue
     key=str(cat)
     old=index[val].get(key)
     if old is None or (old['match_method']!='exact product name' and method=='exact product name'):
      index[val][key]=dict(rec,match_method=method)
  book.close()
 drugs=json.loads(a.input_json.read_text(encoding='utf8'))['drugs'];out=[]
 for d in drugs:
  if d['target']['id']!='unclear':continue
  hits=index.get(normal(d['generic']),{})
  for row in hits.values():
   url=row['product_url']
   if url.startswith('http://selleckchem.com/'):row['product_url']='https://www.selleckchem.com/'+url.removeprefix('http://selleckchem.com/')
   elif url.startswith(('http://www.selleck.cn/','http://www.selleckchem.com/')):row['product_url']='https://'+url.removeprefix('http://')
   elif not url or url.strip().upper()=='N/A':row['product_url']=row['library_url']
   out.append(dict(drug_key=d['key'],generic=d['generic'],source_id_count=len(d['source_ids']),product_count=len(hits),**row))
 a.out.parent.mkdir(parents=True,exist_ok=True)
 with a.out.open('w',encoding='utf8',newline='') as f:
  cols=['drug_key','generic','source_id_count','product_count','catalog_id','product_name','target_categories','product_url','library_url','library_sha256','match_method']
  w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(out)
 print(json.dumps({'unknown_drugs_screened':sum(d['target']['id']=='unclear' for d in drugs),'drugs_with_catalog_leads':len({x['drug_key'] for x in out}),'catalog_rows':len(out)},indent=2))
if __name__=='__main__':main()
