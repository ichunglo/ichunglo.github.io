# FDA pending lead review — standalone decisions

## Integration decision

Eight non-overlapping salt/moiety matches and clopidogrel were added to FDA evidence. The chlorhexidine and enlicitide salt pairs were consolidated with FDA-backed source records, with complete study lists deduplicated by trial ID. Prodrug relationships remain distinct and are not represented as independent approvals of their active metabolites. Unresolved and rejected leads remain held. Counts below describe the original review, before integration.

## Scope and result

Reviewed the 25 `review_required` rows in `fda-all-years-decisions.csv` (input SHA-256 `4ff991e1eef02c6fa7741b6a43b6895f0df124aea898cc185e3b4e6682fcf7d3`). `fda-pending-next-decisions.csv` preserves the original columns and adds the relationship, FDA identity source, existing related source record, and independent current FDA API product/date check. No shared builder or dashboard was changed.

| Decision | Count | Interpretation |
|---|---:|---|
| `verified_salt_moiety` | 11 | FDA evidence supports a named product/active-moiety or formulation relationship; includes the polymer complex dextromethorphan polistirex and enlicitide naming, not solely simple salts. |
| `verified_prodrug_relationship` | 6 | FDA confirms a prodrug-to-active-drug relationship; the distinct chemical entities must remain distinguishable. |
| `unresolved` | 6 | Evidence does not establish the required dataset-to-product identity at a safe level of specificity. |
| `rejected_prefix` | 2 | The candidate is a different drug or chemical; the shared prefix is misleading. |

Verified salt/moiety/formulation relationships: alendronic acid, bethanechol, chlorhexidine, chloroquine, clopidogrel, dextromethorphan, enlicitide, fitusiran, pyridostigmine, rocuronium and umeclidinium. Verified prodrug relationships: azilsartan, baloxavir, candesartan, ceftobiprole, dabigatran and isavuconazole. These categories confirm the stated relationship, not the independent identity of every ChEMBL source ID or permission to merge records.

Unresolved: calcitonin (salmon species/sequence), fish oil (mixture and formulation), icosapent (ester and source identity), riboflavin (phosphorylated derivative), sodium fluoride (F-18 isotopic formulation), and xenon (Xe-133 isotope). Rejected: choline versus choline fenofibrate, and hydrogen versus hydrogen peroxide. These decisions do not establish that the source drugs are unapproved.

## Existing related records checked first

The source scan compared names, generics and brands in `data/generated/unified-drug-target-landscape-2015-2026.json` and checked `fda-salt-identity-merges.csv`. Already FDA-backed related source records include baloxavir marboxil (2018), ceftobiprole medocaril (2024), chlorhexidine gluconate (1976), dabigatran etexilate (2010), enlicitide decanoate (2026) and isavuconazonium (2015). These are potential duplicate counts at a product or active-moiety reporting level, depending on the intended granularity; the prodrugs are chemically distinct from their active metabolites. Their source IDs and existing years are in the CSV. Icosapent ethyl (2012) and riboflavin 5'-phosphate (2025) are already FDA-backed related records, but their pending lead identities remain unresolved. The existing hydrogen peroxide and xenon Xe-129 records are distinct chemicals/isotopes, not duplicates of hydrogen or Xe-133. No automatic merges are proposed. A name-based scan is not proof that other aliases do not exist.

## Evidence and cautions

All 25 candidate application/product-number/brand and original approval date combinations were rechecked against the current FDA Drugs@FDA API and returned matching original AP records. Identity evidence is separately linked per row; examples include the [BINOSTO label identifying alendronate sodium and free alendronic acid](https://www.accessdata.fda.gov/drugsatfda_docs/label/2026/202344s022lbl.pdf), the [FDA ceftobiprole review distinguishing prodrug and metabolite](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2024/218275Orig1s000ChemR.pdf), and the [FDA dabigatran review](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2010/022512Orig1s000ClinPharmR_Corrrected%203.11.2011.pdf). Some FDA PDF links returned HTTP 404 to the local requests client although their indexed FDA documents were accessible through web retrieval; users should independently check those documents if their browser or network encounters the same restriction. The API label endpoints are live and may change.

The dates are original application approval dates, not necessarily the approval dates of the specific presentation, not proof of first approval across all products or salts, and not evidence of current marketing. An API product record and its application date do not independently establish every dataset source identifier, indication, species, isotope, or formulation. Prodrug-to-metabolite, salts, polymer complexes and broad mixtures require different integration rules. In particular, a reported approval of a prodrug must not be described as approval of its isolated active metabolite. Existing dashboard counts and years should not be updated from these files without source-ID reconciliation, explicit granularity rules and a separate validated integration.
