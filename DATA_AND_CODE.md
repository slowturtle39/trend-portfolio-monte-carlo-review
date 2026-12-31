# Data, code and reproducibility

## Status in one paragraph
`model/` contains the core simulation code curated from the original files with the minimal
edits listed below. **The full historical run was not re-executed after curation.** The bounded synthetic review checks in [review/](review/README.md) were executed against the public core functions; those checks are not a rerun of the historical results. It needs third-party data that is
not redistributed here. The original orchestration script (`run_v3_r2.py`) imports gate, tax
and hybrid-stress modules that are not released, so `--stage` runs will not work as shipped;
the core functions it calls (`run_cell`, `run_stress_cell` for non-hybrid events,
`world_paths`, `make_products`, `account_paths`, `summarize`) are included. Rows for the
author's current mix cannot be re-run because its weights are withheld; you can supply your
own comparator instead. Results in `results/` are extracted from the original output files,
not regenerated.

## Reviewing a cell (reference sketch, not a supported runnable workflow)
From `model/mc/v3/src`, with the data below in place: build a spec like the Stage 3 specs in
`run_v3_r2.stage3()` (seed 43001, batch size 128, 50,000 paths) using the Stage 2 shortlist in
`results/stage2_shortlist.json` plus `model_core.always_shown()`, then call
`run_v3_r2.run_cell(spec)`. Results for released mixes do not depend on which other mixes are
in the run. Note: with fewer always-shown mixes, `final_path_count()` projects a slightly
different runtime; the reported run used 50,000 paths.

Optional comparator: create `model/comparator_weights.json` (see
`comparator_weights.example.json`). It is added under the label CUR-NOW.

## Required inputs (not included)
| Location under model/ | Content | Source |
|---|---|---|
| sources/data/all-assets-monthly.csv, cash-returns-monthly.csv, managed-futures-monthly.csv, jst-real-returns-2025.csv | monthly panel, cash, trend proxy, 16-country annual returns | Flament's public replication repository (see BIBLIOGRAPHY); file locations as in its data provenance notes; JST data under CC BY-NC-SA 4.0 |
| mc/data/FRED_EXGEUS.csv, FRED_EXUSEU.csv, FRED_DEUCPIALLMINMEI.csv, FRED_CP0000EZ19M086NEST.csv, FRED_DGS30.csv, FRED_IRLTLT01DEM156N.csv | FX, German and euro-area CPI, 30-year Treasury, German 10-year yield | FRED |
| mc/data/French_*.zip (US and developed 3-factor daily/monthly, developed 5-factor, 6 portfolios on size and book-to-market, momentum, profitability) | market, daily variance, factor-fund proxies | Kenneth French Data Library |
| mc/v3/data/US_10Y.csv, US_CASH.csv, EUR_CASH.csv, DE_10Y.csv, DE_30Y.csv | 30 Sep 2026 yield/cash anchors | FRED, ECB, Bundesbank; URLs and original SHA-256 in `model/mc/v3/data/SOURCE_MANIFEST.json` (the code checks these hashes) |
| mc/v3/data/UNRATE.csv | timing rule 2 only | FRED |
| mc/v3/data/AQR_Commodities_Long_Run_Monthly.xlsx (optional) | commodity add-on only; hash-pinned to the 2025-05 vintage | AQR Data Library |
| mc/data/MERFX_adjusted_monthly_1989_2025.csv (optional) | merger-arbitrage add-on only; derived from a secondary price site | not supplied; cannot be reproduced exactly |
| mc/data/measurement_2026_11/MANAGER_NET_RETURNS_USD.csv | live-fund comparison table after stress cells | not supplied |

Exact file names of the French zips are set in `engine.py` (`FACTOR_INPUTS`) and `gate_g2.py`.
Newer downloads may differ from the original vintages; hashes are given where the code checks them.

## Not reproducible from this release
- Current-mix rows (weights withheld).
- S-HYB stress cells (need a gate module and the vendored Flament trend code; not included).
- Validation gates V1–V9, tax cells, the factor-slice follow-up.
- Exact commodity and merger-arbitrage vintages.

## Every change made to the copied code
Line endings were normalised to LF. Otherwise:
- `model/mc/src/gate_g2.py`: Copied unchanged (line endings normalised to LF).
- `model/mc/src/engine.py`: Removed v2.1 PORTFOLIOS/EXPLORATORY_PORTFOLIOS, weight_matrix and initial_weight_matrix (private holdings row and private starting-balance branch); unused by v3. Merger-arbitrage (MA) input made optional: if absent, the MA column is 0. No released main-grid mix uses MA; add-on results require the omitted data. Removed v2.1 sim_terminal and sim_paths (private branch); unused by v3.
- `model/mc/v3/src/engine_v3.py`: Copied unchanged (line endings normalised to LF).
- `model/mc/v3/src/model_core.py`: Added imports for the user-comparator loader. always_shown(): private CUR-NOW holdings and its five variants removed; optional user-supplied comparator_weights.json added under the label CUR-NOW.
- `model/mc/v3/src/country_mapping.py`: Copied unchanged (line endings normalised to LF).
- `model/mc/v3/src/data_v32.py`: Comment only: private note filename replaced by a description.
- `model/mc/v3/src/comm_v3.py`: Commodity (COMM) input made optional; hash check unchanged when the file is present.
- `model/mc/v3/src/report_v3.py`: Copied unchanged (line endings normalised to LF).
- `model/mc/v3/src/run_v3_r2.py`: Broker-specific label text removed. Broker-specific label removed. final_path_count(): appends to private internal logs removed (path-count rule unchanged). main(): Dutch draft-tax stage calls removed (tax modules and private parameters not released).
- `model/mc/v3/src/run_custom_2026_11_10.py`: Docstring wording. Private holdings weights replaced by the optional user comparator. Private CUR-NOW and CUR-MAN rows removed from MIXES. Unreleased 'extra' follow-up removed; user comparator inserted when supplied. Paired comparisons only when a comparator is supplied.
- `model/mc/v3/src/run_cost_2026_11_13.py`: Docstring wording. Docstring: private note path and forum citations replaced. Private rows skipped when absent. Paired comparisons only when a comparator is supplied.

## Review-only update (31 December 2026)

The three large batch scripts retain their previously released computational functions and historical CLI bodies for inspection. Direct command-line execution is now disabled; the old CLI bodies are retained as comments. The synthetic review fixture and its expected outputs use only artificial paths. No reported numerical result, input assumption, decision rule or calculation function was changed. The full historical data and production pipeline remain withheld. This is not a means of revoking copies or previous Git revisions.
