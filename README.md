# Levered equity + trend portfolio: Monte Carlo review package

A deliberately small, curated research release so that others can review one private
investor's portfolio simulation: the method, the assumptions, the exact selection rule,
the selected results and the sensitivities that matter. It is **not** a complete archive
of the project and **not** investment advice.

## Research-review edition

This repository is for methodological scrutiny, not a deployable investment product.
The published calculations and result extracts remain inspectable. A small, deterministic
fixture exercises the core accounting and trend transforms without market data or a full
simulation run: `python review/check_synthetic.py`. See [review instructions](review/README.md).

The large research sweeps are retained as reference source but their direct command-line
entry points are disabled. The historical data, full orchestration, private portfolio
weights, unreleased tax/lifecycle code and production infrastructure are not included.
Synthetic checks do not reproduce the empirical results. No commercial reuse licence is
granted by this release; see [licence and attribution](LICENSE_AND_ATTRIBUTION.md).

## Headline (central scenario)

Simulated, not forecast. 30 years, hypothetical €80k start plus €2,000 per month
(nominal, not inflation-indexed), contributions routed to underweight sleeves with no
sales, results in real (inflation-adjusted) EUR **before personal tax**. 50,000 paths,
resampled 1971–2025 history (world "R"), return levels blended halfway between history
and today's forward-looking estimates (w = 0.5), trend net Sharpe centred at 0.395.

| Portfolio | CAGR | CAGR, trend Sharpe 0.2 | Median max DD | P90 max DD | P(DD>50%) | Median wealth | P10 wealth | Reaches €1m | Years to €1m, if reached |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100% world equity | 4.5% | 4.5% | −57% | −74% | 74% | €1.5m | €0.5m | 81% | 18.2 |
| Current mix (weights withheld) | 6.5% | 5.9% | −62% | −75% | 89% | €2.3m | €0.7m | 91% | 15.1 |
| Model's pick: SC2X 10 / gold 10 / MAN 80 | 8.6% | 6.7% | −46% | −59% | 33% | €3.6m | €1.3m | 98% | 14.9 |
| Adjusted: SC2X 30 / gold 5 / DBi 10 / BNP 10 / MAN 45 (post hoc) | 8.1% | 6.5% | −47% | −62% | 40% | €3.2m | €1.2m | 97% | 15.2 |

CAGR = median time-weighted real return (ignores contributions); wealth columns include
contributions. "Years to €1m" is the median **only among paths that reach €1m within
30 years**; read it together with the reach probability. Full-precision values are in
`results/`. The current-mix row is the author's actual holdings: its outcome metrics are
published, its exact weights are withheld, so that row cannot be re-run from this release.

## Selection rule (as actually applied)
1. Floor: P10 wealth at least equal to 100% world equity's P10 in all 8 decision cells
   (R and C worlds at w = 0, 0.5, 1, plus trend Sharpe 0.20 in R and C at w = 0.5).
2. Highest median in the central cell, **except** a mix within 5% of that median wins if its
   P90 maximum drawdown is at least 5 points shallower or its share of paths with a >50%
   fall is at least 10 points lower. The shallowest such mix is taken.

The top median was SC2X 10 / MAN 90 at €3.708m; the pick,
SC2X 10 / gold 10 / MAN 80 at €3.561m,
qualified on both drawdown tests. The protocol asks for a region, not one mix; see METHODS.md.

## Most important caveats (details in LIMITATIONS.md)
- The ranking rests on an assumed trend net Sharpe (0.30–0.49 centres). At 0.20 with higher
  stacked-fund costs, the post-hoc adjusted mix only matches the current mix on median
  (ratio 1.02 resampled, 0.99 country world); at 0 the current mix
  beats the model's pick on median.
- One young fund (MAN, launched November 2026) carries 45–80%. Fund closure is not modelled.
- Rules were frozen before the second run, but MAN and the 7-sleeve grid were added after a
  first run; the adjusted mix and cost tests are post hoc.

## Contents
- METHODS.md: model, assumptions, worlds, stages and counts, decision rule, design history.
- RESULTS.md: generated summary tables from `results/`.
- LIMITATIONS.md: what is and is not tested.
- DATA_AND_CODE.md: data sourcing, reproducibility status, every code change.
- BIBLIOGRAPHY.md: short annotated sources and product documents.
- LICENSE_AND_ATTRIBUTION.md.
- `results/`: curated full-precision extracts (CSV/JSON).
- `model/`: core model code curated from the original files (historical run not re-executed after curation).
