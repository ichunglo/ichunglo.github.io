# FDA original product approvals, 2015–2026

This is an **additive** layer. It does not alter the unified historical SQLite database, infer that a historical drug has an FDA approval, or change target–drug relationships. Annual counts are original qualifying **product approval events**, not all drug approvals and not target-level counts.

## Sources and scope

* CDER: FDA's annual **novel drug** lists and the [1985–2025 NME/new biologic compilation](https://www.fda.gov/drugs/drug-approvals-and-databases/compilation-cder-new-molecular-entity-nme-drug-and-new-biologic-approvals). The compilation and annual lists may differ in definitions or revisions; compare them before calling a year complete. In particular do not assume all original BLAs are on the annual novel list.
* CBER: original eligible cell and gene therapy products, using [FDA's approved product list](https://www.fda.gov/vaccines-blood-biologics/cellular-gene-therapy-products/approved-cellular-and-gene-therapy-products), annual biological approvals, individual FDA approval letters and labels. Review exclusions including vaccines, blood and plasma products, manufacturing licenses, supplements, duplicate products and ineligible categories consistently across all years. FDA pages can lag or disagree; retain the conflicting evidence and resolve the event before marking coverage complete.
* Original approvals are counted once per eligible product event, including a combination product once. A drug can have multiple events; this count does not equal counts of distinct ingredients. Do not sum target-level drug counts to get the number of products.

The importer checks structure and basic consistency, **not whether FDA evidence was interpreted correctly**. A human curator is responsible for determining scope, original dates, inclusion, completeness and the regulatory center. Never populate `complete` merely because a list was fetched. A zero for a complete year means a curator established zero qualifying events, not that no records were available.

## Curator inputs

Copy the header templates to separate working files and fill them with evidence. UTF-8 CSV, one row per product event and source observation. Multiple evidence rows may use the same stable `event_id` only if all event-level fields agree; source URL, retrieval date and notes may differ. All source URLs must be HTTPS FDA domains and refer to the original evidence. For counted events, record the ingredient and indication. Record the original FDA application number when available; the numbered CDER annual list is also accepted as evidence of a listed original product when its application number is absent, and that missing number stays blank.

* `fda_2026_events_template.csv`: `center` = `CDER` or `CBER`; `scope_category` = respectively `novel_drug` or `cell_gene_therapy`. `review_status` = `verified`, `pending`, or `excluded`. `include_in_annual` = `yes`, `no`, or `pending`; `yes` requires `verified`, an active ingredient, indication, and either an application number or the exact FDA CDER annual-list URL for that year. For excluded rows supply `exclusion_reason`. Use `pending` for unresolved eligibility; do not guess indication or approval date. Indication and patient population are FDA-supported summaries, not inferred from targets; population can be blank if the source is not specific. Use ISO dates throughout. An NDA/BLA/STN application number with optional `/0` is normalized for duplicate detection; nonzero supplements are not accepted as original approvals. A numeric collision across applications is held for review, not automatically merged.
* `fda_2026_coverage_template.csv`: one row per year/center. Status `not_reviewed`, `partial`, or `complete` describes the curator's assessment of **the defined scope as of the review date**. `partial` and `complete` require the FDA source URL and review `as_of` date. An absent row is treated as `not_reviewed`. A complete year cannot contain pending eligibility decisions. For `complete`, supply the independent checked `reconciled_count`, an FDA `reconciliation_source_url` and meaningful `reconciliation_notes`. The number must equal distinct included event IDs. For a complete zero, the reconciliation URL must be a different FDA page and the notes must explain the scope and the search against both sources (at least 30 characters). Two FDA URLs alone do not prove absence; the curator must assess whether the sources actually support the claim. Otherwise leave coverage `partial` or `not_reviewed`. Old coverage CSVs without the three new columns remain usable for incomplete years; add the columns before marking a year complete.
* `fda_2026_crosswalk_template.csv`: optional event-to-v6 drug identity. Use `verified`, `candidate`, or `rejected`, with `identity_basis`, FDA evidence URL, and `--baseline` mandatory for verified identities. A combination may map to multiple drug identities; mappings are identity assertions only and must not assert an approved mechanism or target. Review identity ambiguity instead of automatically matching a normalized name.

## Build

From the `Scientific_Blog` root, using Python 3.9+:

```powershell
python scripts/fda_2026_build.py `
  --events data/fda-2026/curated-events.csv `
  --coverage data/fda-2026/curated-coverage.csv `
  --crosswalk data/fda-2026/curated-crosswalk.csv `
  --baseline 'C:/path/to/unified-drug-targets.sqlite' `
  --as-of 2026-12-29 `
  --output-dir data/fda-2026/generated
```

Crosswalk and baseline arguments are optional; omit both when identity review is not ready. A crosswalk containing verified rows requires a baseline; candidate-only or rejected mappings can be staged without one. Use the actual retrieval cutoff rather than the example date. Output files are never overwritten: select a new output directory for each build. The baseline is read only; output SQLite, input SHA-256 hashes and manifest are independent of it. Input hashes identify the exact source of a build, not the quality of curation.

## Dashboard contract

`generated/fda_2026_annual.json` contains `as_of`, `scope`, `source_urls`, `limitations`, and `years`, with one row for each year 2015–2026:

```json
{"year": 2026, "cder_count": 61, "cber_count": null, "total_count": null,
 "cder_coverage": "complete", "cber_coverage": "not_reviewed",
 "cder_as_of": "2026-12-29", "cber_as_of": null}
```

The example is illustrative only, not a release count. A center's count is an integer only where its review status is `complete`; `partial` and `not_reviewed` produce `null`. The total is `null` unless both centers are complete. Show `null` as “not yet assessed” or “incomplete”, never zero. Show each center's separate as-of date, particularly for an open calendar year.

`fda_2026_layer.sqlite` contains `fda_product_event`, `fda_event_source`, `fda_coverage` and `fda_drug_crosswalk`; `fda_2026_manifest.json` gives file hashes and build counts. Keep raw FDA evidence and curator review decisions alongside the input files. To join the separate output to v6, attach it read-only and join only `match_status='verified'` to `drugs.drug_id`. Never count an event once per crosswalk row; aggregate distinct `event_id`.

Run validation with `python scripts/fda_2026_test.py`. No dataset generated from the templates is a completed FDA review.
