import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/fda-2026-curation'
OUT = BASE / 'cber-review-2015-2022-records.json'
CSV = BASE / 'cber-review-2015-2022-events.csv'
REPORT = BASE / 'cber-review-2015-2022-handoff.md'
# Dated original FDA approvals. Indications are concise paraphrases of those letters;
# these are not a substitute for checking the original approved labels.
DATA = {
'ADSTILADRIN':('164030','Adults with high-risk BCG-unresponsive non-muscle invasive bladder cancer with carcinoma in situ, with or without papillary tumors.'),
'HEMGENIX':('163466','Adults with hemophilia B who use factor IX prophylaxis, have current or historical life-threatening hemorrhage, or have repeated serious spontaneous bleeding.'),
'SKYSONA':('161665','Boys aged 4–17 years with early, active cerebral adrenoleukodystrophy, to slow progression of neurologic dysfunction.'),
'ZYNTEGLO':('160994','Adults and children with beta-thalassemia who require regular red blood cell transfusions.'),
'CARVYKTI':('156572','Adults with relapsed or refractory multiple myeloma after at least four prior lines including a proteasome inhibitor, an immunomodulatory agent, and an anti-CD38 monoclonal antibody.'),
'RETHYMIC':('152935','Immune reconstitution in pediatric patients with congenital athymia.'),
'STRATAGRAFT':('150131','Adults with thermal burns containing intact dermal elements for which surgical intervention is clinically indicated.'),
'ABECMA':('147062','Adults with relapsed or refractory multiple myeloma after at least four prior lines including an immunomodulatory agent, a proteasome inhibitor, and an anti-CD38 monoclonal antibody.'),
'BREYANZI':('145712','Adults with relapsed or refractory large B-cell lymphoma after at least two lines of systemic therapy, including specified subtypes; not indicated for primary CNS lymphoma.'),
'TECARTUS':('140415','Adults with relapsed or refractory mantle cell lymphoma.'),
'ZOLGENSMA':('126130','Children younger than two years with spinal muscular atrophy and biallelic SMN1 mutations.'),
'LUXTURNA':('https://www.fda.gov/files/vaccines%2C%20blood%20%26%20biologics/published/December-19--2017-Approval-Letter---LUXTURNA.pdf','Patients with confirmed biallelic RPE65 mutation-associated retinal dystrophy.'),
'YESCARTA':('https://www.fda.gov/files/vaccines%2C%20blood%20%26%20biologics/published/October-18--2017--Approval-Letter---YESCARTA.pdf','Adults with relapsed or refractory large B-cell lymphoma after at least two lines of systemic therapy, including specified subtypes; not indicated for primary CNS lymphoma.'),
'KYMRIAH':('106989','Patients up to age 25 with B-cell precursor acute lymphoblastic leukemia that is refractory or in second or later relapse.'),
'IMLYGIC':('','Local treatment of unresectable cutaneous, subcutaneous, and nodal lesions in patients with melanoma recurrent after initial surgery.')}

def main():
    for p in (OUT, CSV, REPORT):
        if p.exists(): raise FileExistsError(p)
    old = json.loads((BASE / 'cber-products-2015-2022-partial.json').read_text(encoding='utf-8-sig'))
    if {x['product'] for x in old} != set(DATA): raise ValueError('Input candidate set changed; review before applying.')
    rows=[]
    for item in old:
        name=item['product']; source, indication=DATA[name]
        letter = (source if source.startswith('https:') else 'https://www.fda.gov/media/'+source+'/download') if source else ''
        status='original_approval_letter_reviewed' if letter else 'primary_approval_letter_not_yet_located'
        scope='include_proposed' if name not in ('RETHYMIC','STRATAGRAFT') else 'scope_decision_pending'
        notes=[]
        if name=='CARVYKTI': notes.append('Prior search URL queried 125786; original letter identifies 125746/0.')
        if name=='ABECMA': notes.append('Original letter and FDA review say 2021-03-26; Purple Book advanced search shows 2021-03-03. Prefer signed original letter; discrepancy remains documented.')
        if name in ('HEMGENIX','ZOLGENSMA'): notes.append('Replaces shared FDA media/102616 mutable list with product-specific original letter.')
        if name=='BREYANZI': notes.append('Prior media/146242 is an FDA review, not the approval letter; direct original letter now cited.')
        if name=='SKYSONA': notes.append('2022 original letter does not include the later donor restriction shown on the current product page.')
        if name=='IMLYGIC': notes.append('Date and identity confirmed in Purple Book; FDA orphan record supports indication, but original letter/label not yet reviewed.')
        if scope=='scope_decision_pending': notes.append('FDA lists the product as a cellular/regenerative therapy; project-specific tissue product eligibility still requires an explicit policy.')
        rows.append(dict(year=item['year'], product=name, active_ingredient=item['active_ingredient'], approval_date=item['approval_date'], center='CBER', application_number=item['application_number'], source_candidate_product_page=item['product_page_url'], previous_approval_evidence_url=item['approval_evidence_url'], original_approval_letter_url=letter, alternate_evidence_url=('https://www.accessdata.fda.gov/scripts/opdlisting/oopd/detailedIndex.cfm?cfgridkey=334011' if name=='IMLYGIC' else 'https://purplebooksearch.fda.gov/advanced-search?query=125736' if name=='ABECMA' else ''), original_indication_summary=indication, evidence_review=status, original_label_review='pending', eligibility=scope, record_status='partial_review_not_promoted', notes=' '.join(notes)))
    rows += [dict(year=2016,product='HPC, Cord Blood — Bloodworks',active_ingredient='HPC, Cord Blood',approval_date='2016-01-28',center='CBER',application_number='125585',source_candidate_product_page='',previous_approval_evidence_url='',original_approval_letter_url='',alternate_evidence_url='https://www.accessdata.fda.gov/scripts/purplebooksearch/index.cfm?blaNo=125585&event=productdetails',original_indication_summary='',evidence_review='purple_book_identity_and_date_reviewed',original_label_review='pending',eligibility='scope_decision_pending',record_status='additional_candidate_not_promoted',notes='Unbranded cord blood BLA; assess conventional blood exclusion and obtain original letter and label.'),dict(year=2018,product='HPC, Cord Blood — MD Anderson Cord Blood Bank',active_ingredient='HPC, Cord Blood',approval_date='2018-06-21',center='CBER',application_number='125657',source_candidate_product_page='https://www.fda.gov/vaccines-blood-biologics/cellular-gene-therapy-products/hpc-cord-blood-md-anderson-cord-blood-bank',previous_approval_evidence_url='',original_approval_letter_url='https://www.fda.gov/files/vaccines%2C%20blood%20%26%20biologics/published/June-21--2018-Approval-Letter---HPC--Cord-Blood---MD-Anderson-Cord-Blood-Bank.pdf',alternate_evidence_url='',original_indication_summary='Unrelated donor hematopoietic progenitor cell transplantation with preparative regimen for hematopoietic and immune reconstitution in patients with inherited, acquired or treatment-related hematopoietic disorders.',evidence_review='original_approval_letter_reviewed',original_label_review='pending',eligibility='scope_decision_pending',record_status='additional_candidate_not_promoted',notes='Unbranded cord blood BLA; assess conventional blood exclusion consistently with modified cord blood products.')]
    assert len(rows)==17 and len({(x['application_number'],x['product']) for x in rows})==17
    for row in rows:
        assert row['approval_date'].startswith(str(row['year'])) and len(row['application_number'])==6
        assert all(not u or u.startswith(('https://www.fda.gov/','https://www.accessdata.fda.gov/','https://purplebooksearch.fda.gov/')) for u in (row['original_approval_letter_url'],row['alternate_evidence_url']))
    OUT.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    with CSV.open('x',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    REPORT.write_text('''# CBER 2015–2022 review handoff\n\nStatus: **incomplete**. This is an independent review layer, not a replacement for the existing annual input. No annual count has been established, and no existing files have been modified.\n\nThe 15 prior candidates were matched to product-specific FDA evidence: 14 original approval letters and, for IMLYGIC, the FDA Purple Book plus the FDA orphan record. Two additional cord blood BLAs are included as scope candidates: Bloodworks (2016) and MD Anderson (2018). Original-label verification is pending for every row; concise indications follow approval letters and are not complete original label transcriptions. Do not promote rows to verified annual events until original labeling and applicable inclusion decisions have been reviewed.\n\nThe CARVYKTI search URL previously referenced BLA 125786; the original letter supports 125746/0. ABECMA's original letter and review support March 26, 2021, while the FDA Purple Book advanced search displays March 3; preserve the conflicting evidence. SKYSONA's current page includes a donor restriction absent from the 2022 approval letter; do not backdate it. The former shared media/102616 link is a mutable FDA listing, not a product-specific letter; BREYANZI's former link is a summary review, not a letter.\n\nRETHYMIC and STRATAGRAFT require a consistent decision for tissue/cellular regenerative products. Both cord blood records require a consistent decision on the conventional blood exclusion, including its relationship to modified cord-blood products. FDA's [annual approvals index](https://www.fda.gov/vaccines-blood-biologics/development-approval-process-cber/biological-approvals-year) links historical annual archives; a full historical inventory, including withdrawn or renamed products, remaining 2015–2022 approvals, repeat products, original labels, and all exclusion decisions has not been completed. Missing year rows do not mean zero. Product pages and the Purple Book can change; original letters establish the original event, not current indication or marketing status.\n\nThe record set and CSV are reproducible by running the companion script once on the existing partial JSON; it refuses to overwrite output. Script assertions validate shape, date-year consistency, uniqueness and FDA domains only; they do not independently verify source content or establish completeness.\n''',encoding='utf-8')
    print(f'Wrote {len(rows)} records; 14 of 15 prior candidates have original approval letters; coverage incomplete.')
if __name__=='__main__': main()