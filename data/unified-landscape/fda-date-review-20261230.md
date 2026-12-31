# FDA date conflict review

This is a standalone review, not an integrated dataset change. It covers all **33 drug keys** flagged in `fda-bulk-evidence.csv`: 32 `existing_earlier_date_review` and one `earlier_related_record_review`, comprising **99 source product/submission rows**. The companion CSV has one row per key and preserves the number of source rows. The input SHA-256 is `de0c752821a7a6454f05e6faacf5be58452ee602cb8b728fd423c5c57c559ecb`.

| Disposition | Keys | Instruction |
|---|---:|---|
| Retain earlier year | 28 | Retain the existing year as a supported earlier active-moiety or named-biologic year; preserve the later product application separately. |
| Correct earlier year | 1 | Bupivacaine: add Marcaine hydrochloride NDA 016964, approved 1972-10-03, and revise 1978 to **1972** at the bupivacaine-moiety level. |
| Add earlier year | 1 | Trametinib: add Mekinist NDA 204114, approved 2013-05-29, and record **2013** at the trametinib-moiety level. |
| Identity or scope unresolved | 3 | Investigate sodium, zinc, and collagenase as described below; do not apply a replacement year from this review. |

For bupivacaine, an independent [FDA pharmacology review](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2021/209511Orig1s000PharmR.pdf) identifies the 1972 Marcaine application and its hydrochloride form. For trametinib, FDA's [Mekinist approval package](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/204114Orig1s000Approv.pdf) confirms the 2013 date. In the currently generated JSON, bupivacaine still has 1978, while trametinib has no FDA evidence and `has_fda` is false. These observations do not imply a new dashboard count: integration and recomputation are separate work.

The `sodium` key combines multiple source IDs; an FDA 1983 sodium acetate approval does not validate or disprove the existing 1971 date for the various combined records. Split and trace the original ingredients and evidence before assigning dates. The `zinc` key combines a 1987 zinc sulfate approval with a 1997 zinc acetate product; these are distinct ingredients and neither date should automatically be transferred to the other. `collagenase clostridium histolyticum` has an earlier 1965 Santyl record, but its equivalence to the precisely defined Xiaflex/Qwo biological substance is unresolved. FDA's [GSRS record](https://precision.fda.gov/ginas/app/ui/browse-substance?search=root_codes_comments%3A%22collagenase+clostridium+histolyticum%22) associates both Santyl and Xiaflex with a broad substance, whereas the [Xiaflex label](https://www.accessdata.fda.gov/drugsatfda_docs/label/2022/125338s129lbl.pdf) describes a defined two-collagenase mixture. Keep the earlier date provisional and compare product composition and source identifiers.

## Method and limits

The evidence file was grouped by `drug_key`; product rows were not counted as independent drugs. The earlier related candidates were sorted by approval date, not by their original display order. All 105 distinct applications named in the flagged rows were queried through FDA's openFDA Drugs@FDA API, last updated **2026-12-28** as returned by the API. For each key, the CSV verifies that both the selected earliest related application (when present) and the exact-name application have an approved original submission on the stated date and a product with the named ingredient and brand. The row-level URLs reproduce those checks. The input's prior snapshot and this newer API are different data sources in time, not identical snapshots; API records may change. openFDA notes that its data are unvalidated. The FDA [data-file documentation](https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files) and [initial approval guidance](https://www.fda.gov/media/133937/download) explain the underlying records and active-moiety approach.

An application approval date is not necessarily a particular strength's first approval, the represented dataset brand's approval, an indication approval, or proof of the earliest possible approval across all FDA records. The 28 retained years are supported by the listed earlier applications, not proven globally earliest. Salts are distinguished from the free ingredient; hydrocortisone acetate is an ester, not a salt. Recombinant and suffix-bearing biologics are treated as related named substances without asserting formulation identity or interchangeability. The earlier-related screen is name based and does not exhaust aliases, combinations, biologics or all prior records. A 2015–2026 product approval must not be substituted for an earlier ingredient-level year merely because its name matches exactly.

## Instructions for a later integration

1. Independently review the two proposed corrections and add the cited application-level evidence without deleting existing product evidence. Keep product dates and ingredient/moiety dates in separate fields or clearly scoped evidence.
2. Resolve the three identity cases from source IDs, FDA substance/product records and compositions; split merged keys where appropriate. Do not use blank `proposed_moiety_year` as a deletion command.
3. Recompute `first_fda_year`, `has_fda`, window flags and cohort membership from all accepted evidence under an explicitly chosen window rule. Validate against the then-current dataset and audit counts; a later product approval and an earliest-ingredient-year window answer different questions.
4. Make any builder, dashboard, rebuild or publication changes in a separate reviewed task. This review does not perform them.

## Integration update

The two supported earlier active-moiety dates were applied using `fda-earlier-moiety-decisions.csv`; the original FDA product records remain in the dataset. Sodium, zinc and collagenase remain unresolved. Neither earlier date changes a 2015–2026 approval count.
