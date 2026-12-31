# Limitations

**Concentration in one young fund.** The pick holds 80% and the adjusted mix 45% in one
stacked ETF launched in November 2026, with almost no live record. Its documents allow
closure if it stays small. Fund closure, strategy change and forced switching are not modelled.

**Trend assumption.** MAN is roughly 1× equity + 1× trend, so the ranking rests on the trend
premium. Live evidence: three trend indexes earned net Sharpe ~0.18–0.24 over 2010–2025 and
SG Trend ~0.05 over 2010–2018; from 2000 the SG indexes are nearer 0.3. Model centres 0.30–0.49
are assumptions; 0.20 is in the floor and 0.00 is information only. At 0.00 the current mix
beats the pick on median.

**Manager structure.** All trend exposure shares one proxy signal plus noise (correlation 0.65;
0.80 sensitivity). Measured on five live programmes over 54 common months the mean was 0.654
(pairs 0.513–0.805); some replicator pairs run higher over short windows. Diversifying managers
in the model cannot protect against trend failing as a whole. Manager-specific shortfall is
tested only with a ±2%/yr persistent gap, which is not MAN's real structure.

**What is not tested robustly.** Simultaneous failure of trend and equity beyond the chosen
historical events; structural breaks in the trend proxy; real fund tracking and financing.

**Selection and overfitting.** The pick is not the top median; it is the documented close-call
winner (see METHODS.md). MAN and the grid were added after a first run; the adjusted mix and
cost tests are post hoc. The overfitting diagnostic (PBO 0.72) uses static historical scores.

**Years to €1m.** Reported medians are conditional on reaching €1m; always read them with the
reach probability (world equity ~81%, current ~91%, pick ~98%).

**Scope of the grid.** Factor funds (e.g. global small-cap value) and commodities were not grid
members; they were tested only as add-ons or replacements. Their absence from the pick reflects
the design and does not show they are unhelpful.

**Accounting.** €80k start is a round hypothetical; contributions are nominal; no sales in the
base; results before personal tax (tax cells exist but are not released). Monthly proxies, not
fund NAVs. Equity proxy is MSCI World, not ACWI.

**Products.** Gold is an exchange-traded commodity (ETC), not a UCITS fund; EU retail access
depends on the venue. Winton's €25k minimum applies to one share class; other classes differ.

**Numerical.** 50,000 paths per cell; small differences are within Monte Carlo noise.
