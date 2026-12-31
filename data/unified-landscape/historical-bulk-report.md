# Historical bulk screen

## Independent final review

Neither staged addition was promoted to the dashboard. Clobetasol is investigated for postoperative inflammation and was held under the supportive-treatment exclusion. The levonorgestrel trial is not yet recruiting, and its December 2026 start is estimated rather than actual. See historical-bulk-final-review.csv for the registry links and decisions. The screening counts below describe automated staging, not final acceptance.

This is a staged, local research result. It does not update the dashboard, builder, existing enrichment, or published site.

The screen covers all 27,932 historical drug records. It indexes exact normalized historical names in the saved 2015–2026 arm files, then checks unique historical name and ChEMBL alias, existing cohort and enrichment identity, curated supportive-use exclusions, one clinical historical relationship explicitly labeled primary in the underlying evidence, one matching human gene and one concordant Open Targets mechanism. A qualifying registry record must also match the same ChEMBL ID in a single-drug, quality-controlled Open Targets clinical report with a phase 1–3 designation. The intervention and experimental arm must both contain the historical name and pass the existing arm filter. This last restriction deliberately loses some valid aliases and coded arm names.

| Disposition, evaluated in order | Historical records |
| --- | ---: |
| No exact historical name in saved registry interventions or other names | 24,290 |
| Already represented in cohort or prior enrichment, including normalized salt name | 1,971 |
| Ambiguous or unmatched ChEMBL identity | 856 |
| Historical association not source-labeled primary | 497 |
| Multiple or uncertain historical target assertions | 216 |
| No qualifying identity-linked experimental arm | 77 |
| Identified supportive or replacement treatment | 9 |
| Open Targets mechanisms multiple or conflicting | 7 |
| No corroborating mechanism | 4 |
| Historical target not uniquely mapped | 3 |
| Added | 2 |

The rows are mutually exclusive first-failure decisions; they are not independent counts of all problems. The screen includes a separate row for each historical drug. `historical-bulk-additions.json` retains the original historical relationship and all its source evidence rows, ChEMBL identifier, Open Targets mechanism and references, and qualifying trial and arm. `historical-bulk-screen.csv` retains every disposition and candidate ID. Input hashes in the additions identify the historical JSON, SQLite, prior enrichment, baseline, and both source manifests; the manifests in turn record hashes of each parquet and registry year. The script verifies parquet and registry hashes before matching.

| Historical candidate | Primary target | Trial | Mechanism reference |
| --- | --- | --- | --- |
| Clobetasol propionate (CHEMBL1159650) | NR3C1 | [NCT05724446](https://clinicaltrials.gov/study/NCT05724446), 2023, phase 3 | [PMID 9891987](https://europepmc.org/abstract/MED/9891987) |
| Levonorgestrel (CHEMBL1389) | PGR | [NCT07734155](https://clinicaltrials.gov/study/NCT07734155), 2026, phase 3 | [PMID 19434887](https://europepmc.org/abstract/MED/19434887) |

Both primary designations come from the [paper catalog](https://doi.org/10.1038/s41573-026-01530-3) as preserved in the historical SQLite evidence (`SRC-MOESM4`); the Open Targets mechanism agrees. This does not prove that the named target explains every use or that the databases are independent. Exact name matching is not a chemical-structure identity proof. The registry snapshot is **not the complete registry**: its collector saved only preselected Open Targets study IDs, and its fields omit phase and study type. The phase and interventional designation above therefore come from the matched Open Targets report and the saved query, rather than a fresh registry verification. An experimental arm does not rule out unrecorded background treatment. Existing supportive-use exclusions are incomplete. Records not accepted need further review; the 497 without a primary label in this screen include potentially useful leads.

Reproduce in this workspace (the two external paths are existing local snapshots):

```powershell
python -B scripts/historical-bulk-match.py `
  --ot-input-dir '<Open Targets snapshot directory>' `
  --arm-dir data/intake/ctgov-experimental-2015-2026 `
  --historical-db '<historical SQLite snapshot>' `
  --output-json data/unified-landscape/historical-bulk-rerun.json `
  --output-log data/unified-landscape/historical-bulk-rerun.csv
python -B scripts/historical-bulk-validate.py
```

The matcher refuses to overwrite outputs. The validator checks the named canonical bulk output, not the rerun paths.

For later integration, use an isolated copy of the repository. In that copy only, back up `data/unified-landscape/historical-enrichment.json`, append the two objects from `historical-bulk-additions.json` to its `drugs` array, and keep the other enrichment metadata. Preserve this bulk additions file and screen alongside it; the existing enrichment metadata alone does not capture the additional source hashes. Run `scripts/build_unified_landscape.py` with four new output paths for `--output-json`, `--output-audit`, `--output-crosswalk`, and `--output-manifest` as documented in the existing README. The builder reads the enrichment file at its fixed path and derives crosswalks using `_historical_id`. Check the resulting manifest, audit, crosswalk, duplicate identities, source hashes, and trial/target display before considering deployment. The input cohort would contain 2,567 base drugs + 41 prior additions + 2 bulk additions = 2,610 records before downstream filtering; this is not a prediction of the published website count. No integration or publication has been performed here.
