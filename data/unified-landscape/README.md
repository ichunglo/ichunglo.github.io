# Unified drug-target landscape, 2015–2026

All public dashboard figures read `data/generated/unified-drug-target-landscape-2015-2026.json`. The 2015–2026 Open Targets cohort is the backbone; FDA-reviewed indications and historical source assertions are reconciled into that analysis snapshot. Target-level FDA counts include any recorded FDA approval through 2026, including approvals before 2015. The annual approval chart counts only approvals in 2015–2026. Records with an unknown target or classified as non-targeted therapy remain in the data and audit but are hidden from the website. The study and FDA measures overlap and are not an approval rate. A drug's approval does not by itself verify that every source-assigned target is relevant to the approved indication.

## Source selection and scope

* Use direct, indication-relevant regulator mechanism evidence when available, then existing source-reviewed target assignments, then the Open Targets source assignment. A single source-recorded target is not necessarily a validated primary mechanism for every indication.
* FDA approval counts use the earliest available mapped FDA approval record, including original applications and FDA CDER/CBER product records. A previously reviewed FDA primary indication is preferred when it can be matched. FDA coverage and identity matching remain incomplete, and application dates do not always represent first ingredient approvals.
* Historical paper and TTD records are cross-referenced by unique exact canonical name. This is a candidate identity match, not proof of chemical identity. Conflicting primary assertions are recorded, rather than used to infer another target automatically.
* Additional historical records are included only when a unique ChEMBL identity, one historical target, a matching Open Targets mechanism and a qualifying ClinicalTrials.gov experimental arm agree. These checks reduce but do not eliminate alias errors; the databases may share upstream sources. The 2024 TTD snapshot does not provide complete 2015–2026 coverage.
* The clinical cohort includes selected phase 1–3 experimental arms in studies starting in 2015–2026. Identified comparators, supportive uses, ambiguous matches and many combination arms are excluded. This is a conservative subset, and registry descriptions may omit background therapy. The Open Targets source uses the November 3, 2026 AACT snapshot; registry arm details are dated December 29, 2026.

## Preserved evidence and decisions

* `manifest.json` records input paths, SHA-256 hashes, counts and source-priority policy. For portable checks across Git checkouts, its text-input hashes normalize CRLF line endings to LF before hashing.
* `merge-audit.csv` records the selected and original target, historical-match status, potential conflicts, and inclusion decision for each analysis drug.
* `historical-drug-crosswalk.csv` retains the disposition of every historical drug record. The original `data/generated/audited-landscape-fda2026.json` remains unchanged, including all 40,915 historical drug–target relationships; `data/generated/blog-target-analysis.json` retains the prior indication layer.
* `historical-enrichment-screen.csv` records screening decisions for historical records with study-date candidates. `historical-enrichment.json` holds the accepted additions and hashes of the original snapshots.
* `historical-bulk-screen.csv` records a subsequent screen of all historical records against the preselected registry snapshot. Its two staged candidates were held after a separate scope review, recorded in `historical-bulk-final-review.csv`; they were not added to the dashboard.
* `historical-alias-screen.csv` preserves the bulk ChEMBL alias screen; its 373 target-concordant alias matches are source-link candidates, not new drugs or verified identities.
* `top-target-audit.md`, `top-target-review-report.md` and the corresponding group decision CSVs document the target reviews and group assignments. Multi-target groups are counted separately from individual genes.
* `fda-date-review-20261230.csv` documents 33 FDA date conflicts; `fda-earlier-moiety-decisions.csv` holds two applied corrections. The three ambiguous substances remain unresolved.
* `fda-2026-approval-indications.csv` records FDA summaries of the approved use at the original 2026 approval, not a complete or current label.
* `fda-all-years-confirmed.csv` records additional FDA matches across all years. `fda-all-years-decisions.csv`, `fda-next-decisions.csv`, `fda-pending-next-decisions.csv`, `fda-biologics-next-evidence.csv`, and `fda-ot-source-cross-check.csv` retain the underlying reviewed and unresolved leads. A record of an FDA-approved combination, mixture, or prodrug is not automatically treated as approval of an isolated component or active metabolite. FDA application dates are not necessarily the first approval of an ingredient or its current marketing status. FDA counts include historical approvals; a known withdrawal is shown in the drug details.
* `fda-visible-coverage-20261231.csv` is a per-visible-drug checkpoint of FDA evidence and screened leads, with a dataset hash and counts in the companion JSON. Its no-candidate category describes only a limited name/alias screen of the available Drugs@FDA snapshot and does not mean a drug is unapproved.
* The broad botulinum toxin type A record keeps its source-reported brand in the data but is displayed as an unspecified product: saved trial descriptions do not identify a single licensed toxin product for every study.
* `fda-salt-identity-merges.csv` records reviewed generic/salt pairs. Their source rows remain in the data; the salt duplicate is excluded from dashboard counts and its FDA evidence is attached to the canonical drug. When both source records contain trials, the builder merges them only when both saved study lists are complete and deduplicates by trial ID. FDA describes ROCTAVIAN as factor VIII gene replacement, several factor VIII/IX products as protein replacement, and ADSTILADRIN as interferon gene delivery. Replacement products are held as non-target therapy and ADSTILADRIN as an unclear binding target, rather than treating the delivered protein as a drug target. APADAMTASE ALFA is also held from target rankings because the supplied enzyme itself is not an established binding target.
* `fda-bulk-events.csv`, `fda-bulk-evidence.csv`, `fda-bulk-report.md` and `fda-verified-additions.csv` retain the FDA matching screen and the 12 product records checked against FDA pages. The records provide product approval evidence, not proof of the main therapeutic target.
* `legacy-blog-before-unification.qmd.txt` preserves the previous webpage. Earlier input data, FDA indication records, and curation files remain in their existing locations.

These files are research records, not a complete clinical or regulatory inventory. A conflict flag is a source assertion, not automatically a verified error. Confirm consequential interpretations using the cited primary sources.

## Rebuild

First obtain the inputs documented in `data/opentargets-26.12/README.md`, including the versioned Open Targets source files and the arm snapshot. Then run, choosing new output paths:

```powershell
python scripts/build_historical_enrichment.py --ot-input-dir <opentargets-dir> --arm-dir <arm-snapshot-dir> --output-json <new-enrichment.json> --output-log <new-screen.csv>
```

After reviewing and placing the enrichment output at `data/unified-landscape/historical-enrichment.json`, run:

```powershell
python scripts/build_unified_landscape.py --output-json <new-dashboard.json> --output-audit <new-audit.csv> --output-crosswalk <new-crosswalk.csv> --output-manifest <new-manifest.json>
```

The registry changes over time. Re-running against a new snapshot can produce different results; the manifests identify the inputs used for this release.
