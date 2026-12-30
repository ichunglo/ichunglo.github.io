"""Record reviewed 2023–25 CBER product evidence, keeping annual coverage partial."""
import argparse
import csv
from pathlib import Path

# Broad initial indications checked against FDA's year-specific CBER approval
# pages. The list is a reviewed subset; it does not assert an exhaustive year.
REVIEWED={
 ('CASGEVY','2023'):'Sickle cell disease in patients aged 12 years or older with recurrent vaso-occlusive crises.',
 ('LYFGENIA','2023'):'Sickle cell disease in patients aged 12 years or older with a history of vaso-occlusive events.',
 ('ROCTAVIAN','2023'):'Severe hemophilia A in eligible adults.',
 ('LANTIDRA','2023'):'Type 1 diabetes in eligible adults with recurrent severe hypoglycemia.',
 ('ELEVIDYS','2023'):'Ambulatory children aged 4 to 5 years with Duchenne muscular dystrophy and a confirmed DMD mutation.',
 ('VYJUVEK','2023'):'Wounds associated with dystrophic epidermolysis bullosa in patients aged 6 months or older with COL7A1 mutations.',
 ('OMISIRGE','2023'):'Support of cord-blood transplantation in eligible patients aged 12 years or older with hematologic malignancy.',
 ('RYONCIL','2024'):'Steroid-refractory acute graft-versus-host disease in pediatric patients aged 2 months or older.',
 ('KEBILIDI','2024'):'Aromatic L-amino acid decarboxylase deficiency in adult and pediatric patients.',
 ('AUCATZYL','2024'):'Relapsed or refractory B-cell precursor acute lymphoblastic leukemia in adults.',
 ('TECELRA','2024'):'Previously treated unresectable or metastatic synovial sarcoma in eligible HLA-positive adults with MAGE-A4-positive tumors.',
 ('BEQVEZ','2024'):'Moderate to severe hemophilia B in eligible adults.',
 ('LENMELDY','2024'):'Selected presymptomatic or early symptomatic forms of metachromatic leukodystrophy in children.',
 ('AMTAGVI','2024'):'Previously treated unresectable or metastatic melanoma in adults.',
 ('WASKYRA','2025'):'Wiskott-Aldrich syndrome in eligible adults and pediatric patients aged at least 6 months.',
 ('ITVISMA','2025'):'Spinal muscular atrophy in patients aged 2 years or older with a confirmed SMN1 mutation.',
 ('PAPZIMEOS','2025'):'Recurrent respiratory papillomatosis in adults.',
 ('ZEVASKYN','2025'):'Wounds in adult and pediatric patients with recessive dystrophic epidermolysis bullosa.',
 ('ENCELTO','2025'):'Idiopathic macular telangiectasia type 2 in adults.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--input',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    with args.input.open(encoding='utf-8-sig',newline='') as f:reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
    found=set()
    for row in rows:
        key=(row['product_name'].upper(),row['approval_date'][:4])
        if row['center']=='CBER' and key in REVIEWED:
            if not row['application_number'] or not row['active_ingredient']:raise ValueError('Missing identity: '+str(key))
            row['indication']=REVIEWED[key];row['review_status']='verified';row['include_in_annual']='yes'
            row['notes']=(row['notes']+' FDA annual original approval record reviewed; CBER year-wide coverage remains partial.').strip()
            found.add(key)
    if found!=set(REVIEWED):raise ValueError('Missing expected CBER products: '+repr(set(REVIEWED)-found))
    if args.out.exists():raise FileExistsError(args.out)
    with args.out.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print(f'Reviewed {len(found)} CBER products; year-wide coverage remains partial.')


if __name__=='__main__':main()
