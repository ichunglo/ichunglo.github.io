# FDA bulk match evidence

Offline exact-name candidate screen. No dashboard or curated data was changed. Snapshot filename indicates 2026-11-02; the download time and completeness were not independently established. FDA source: https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files.

- Unified dataset: `data/generated/unified-drug-target-landscape-2015-2026.json (prior snapshot)`; SHA-256 `1f0e9c11d93aabe89da326660c2398c1fd4d7d516a6d84cbec97dfb10e317d64`; 2608 drugs.
- Drugs@FDA ZIP: `fda-drugsatfda-2026-11-02.zip (local input)`; SHA-256 `f4c108a85a68a14708bd6c4a2a65b88bdf102aa70f7a1cd073c7a4b7d9d15de0`.
- Reviewed event input: `data/fda-2026-curation/curated-events-v2.csv`; SHA-256 `d54363eec0fb952f421e6ca300497a6398ed8cf95360cbc49613479264c847c1`. Verified and included events only; row-level source URLs and event identifiers are retained.
- Event evidence: `fda-bulk-events.csv`; 46 event rows, 41 distinct drugs; status counts (event rows): {'already_in_window': 29, 'new_candidate': 17}.
- Evidence: `fda-bulk-evidence.csv`; 1623 product/submission rows for 707 distinct dataset drug keys.
- Distinct drugs by status: {'already_in_window': 275, 'earlier_related_record_review': 1, 'earliest_outside_window': 399, 'existing_earlier_date_review': 32}.
- New Drugs@FDA candidates: 0 distinct drugs, 0 currently website-included.
- New event candidates: 12 distinct drugs, 10 currently website-included. Repeated event IDs may represent distinct source citations. These are potential additions, not verified identities or a revised dashboard count.

The screen compares only the complete generic field with the complete FDA active ingredient after case and whitespace normalization. Duplicate dataset names, obvious combinations, aliases, brands, suffix removal and salt expansion are excluded. Only approved NDA/BLA original submissions with a valid date are considered; the earliest matching exact-ingredient date is selected across the entire snapshot, including dates before 2015. Existing earlier dataset years force review. Earlier FDA ingredient-prefix or exact brand hits are warnings only, never identity matches; they can identify a possible older salt or product and force review for new candidates. All same-day product and submission records are preserved. Status `earliest_outside_window` is supporting audit evidence, not a 2015–2026 match. Dates, application identifiers, product numbers, submission numbers and source links are retained.

This exact-name rule does not establish chemical identity or prove an ingredient's first FDA approval; salts, biologic suffixes, combinations, CBER-only products and data after the snapshot may be missed. Drugs@FDA original application dates do not establish indication-specific approvals, target mechanisms, current marketing status, or that an approval has not been withdrawn. No match does not mean no approval. Existing FDA evidence may use other aliases or sources; compare it before integration.

## Integration after review

1. Review each `new_candidate` in both evidence files against the FDA application and dataset source identifiers, including ingredient identity, all earlier applications and approval status. Resolve `existing_fda_review` and `existing_earlier_date_review` separately; never replace earlier evidence with a later date.
2. For accepted records, preserve the full FDA application/submission/product provenance and the existing evidence. Integrate through a separately reviewed change to the unified data-building pipeline, recompute its earliest FDA year and window membership across all evidence, then regenerate counts and audit artifacts. Do not infer indication or target evidence from this file.
3. Rebuild and validate the dashboard separately; this script neither edits nor publishes it. Reproduce with `python scripts/fda_bulk_match.py --fda-zip <local-snapshot.zip>` and test with `python scripts/fda_bulk_match_test.py`.

## Subsequent review and integration

Twelve distinct candidate products were checked against the FDA CDER novel-approval table or CBER product pages, and are recorded in `fda-verified-additions.csv`. The unified builder incorporates those FDA-reported product approval dates; this does not independently establish every ingredient's earliest approval or its indication-specific target. Other match and date conflicts remain review leads. This report describes the pre-integration snapshot.
