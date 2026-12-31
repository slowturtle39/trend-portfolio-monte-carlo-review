# Methods and assumptions

Labels follow the original protocol: [source] = documented input, [choice] = design choice
with no research establishing the value, [arith] = arithmetic.

## Investor and accounting
- Start €80,000 (hypothetical round figure, not an account balance); €2,000 at the start of
  each month for 360 months, **nominal** (CPI-indexed contributions are a sensitivity cell).
- No withdrawals. Results in real EUR, before personal tax.
- Base rebalancing: each contribution goes to sleeves below target, pro rata to the shortfall;
  no sales. Annual and band (25% relative drift) rebalancing are sensitivities.
- Trading cost 0.25% one way [choice]; 0.10% and 0.50% sensitivities.

## Products (monthly proxies, not fund records)
- EQ: world equity (MSCI World proxy) in EUR, −0.14%/yr.
- SC2X: 1.99× daily-levered world equity with variance drag from daily data, financing at EUR
  cash, −0.45%/yr; +0.2 pp/yr spread sensitivity.
- NTSG: 0.90 equity + 0.60·k bond futures + 0.10 cash − 0.25%/yr; k = 1 (0.7, 1.3 sensitivities).
- DTEH: long US Treasury excess return, duration-scaled, EUR-hedged, −0.10%/yr.
- GOLD: gold in EUR, −0.12%/yr (an exchange-traded commodity, not a UCITS fund).
- Trend managers (DBi, BNP, and the trend leg of MAN): see below; DBi carries USD exposure.
- MAN (Man Active Trend Enhanced UCITS ETF, EUR-hedged class): ~1× world equity + ~1× trend
  per euro, modelled cost 1.69%/yr all-in (set equal to Winton's comparable fund so neither is
  favoured). The issuer's first KID estimates ~2.2% in year 1 (0.97% + 1.27% transaction-cost
  estimate); higher costs are tested in a post-hoc follow-up.

## Return levels (w blend)
level = w × today's evidence + (1 − w) × long-run history, w = 0, 0.5, 1. Each path draws one
constant shift per asset around the level [choice]; timing and co-movement stay historical.

| Input | w = 0 | w = 1 | Per-path SD |
|---|---:|---:|---:|
| World equity, real geometric, EUR | 5.3% | 3.8% | 1.5 pp |
| EUR cash, real | 1.24% | 0.5% | 0.5 pp |
| Trend net Sharpe | 0.49 | 0.30 | 0.15 |
| Gold Sharpe | 0.27 | 0.12 | 0.15 |
| NTSG bond leg / DTEH / long Bund excess | panel history | same-date yields minus cash (30 Sep 2026) | 1 / 1.5 / 1.5 pp |
| Factor premium share of history | 100% | 42% | uniform ±30 pp |

w = 1 equity is the mean of two published 2026 capital-market estimates (3.4% and 4.2%).
Same-date anchors used: NTSG bond excess 1.36%, DTEH 1.78%, long Bund 1.48% (annual).
Weak-trend sensitivities replace the trend centre with 0.20 and 0.00 for all trend exposures.

**Trend manager structure.** Each manager's monthly excess = a·z + c·s + d·e_i + constant,
with z an era-neutral trend proxy (built from the public Flament managed-futures series,
scaled to 12% volatility and shifted so 1971–1997 and 1998–2025 each hit the target Sharpe),
s a shared noise term and e_i own noise; a² = 0.30, c² = 0.35, d² = 0.35, giving a
between-manager correlation of 0.65 (sensitivity 0.80). This anchors on a measured mean of
0.654 across five live programmes over 54 common months (pairs 0.513–0.805). All managers are
treated alike; no manager-specific skill is modelled except in a post-hoc ±2%/yr persistent-gap test.

## Worlds
- **R**: stationary block bootstrap of 659 joint months 1971-02 to 2025-12, mean block 36
  months (12 and 120 as sensitivities).
- **C**: 16 countries' annual real equity, bond and bill returns (JST Macrohistory, extended
  to 2025), 1972–2025, mean block 120 months; each year's months are shifted so the mapped
  equity, bond-excess and cash returns match that country-year. Trend, gold, FX and daily
  variance stay from the panel month.
- **N**: deterministic named histories: each country's worst 30-year real equity window since
  1972 (16 countries; for Japan this is 1990–2019, also the explicitly named window, so 17
  list entries cover 16 unique histories).
- **S**: selected historical events inserted at months 61, 121 and 241 of R paths, reported as
  paired changes versus the same path without the event (no probabilities).

## Stages and counts
- Stage 1 screen: 8,008 grid mixes (SC2X, EQ, NTSG, trend, DTEH, GOLD, MAN in 10% steps) + 17
  benchmark/reference mixes = 8,025 per cell; 5 cells × 5,000 paths (R at w = 0, 0.5, 1; C at
  w = 0.5; R at w = 0.5 with trend 0.20).
- Stage 2 shortlist: floor in all 5 screen cells (7,840 survivors); top 60
  by central median + 10 shallowest P90 drawdown + 30 shallowest within 5% of the top median
  → 70 grid mixes.
- Stage 3: those 70 + 17 always-shown = 87 mixes × 50,000 paths in 23 main
  cells (6 base, 13 R w=0.5 sensitivities, 4 weak-trend), plus the N histories. 50,000 rather
  than 100,000 paths because a pre-set runtime rule triggered.
- Stress: 36 cells (8 events × 3 timings + gold ±10% variants of the two hybrid events) on a
  37-mix subset (top 20 by screen median + 17 always-shown).
- Stage 4: add-ons (5% gold/long bonds, commodities, merger arbitrage, factor funds instead of
  EQ, Winton swap) on the 10 highest-median floor-passing mixes plus always-shown. Tax and
  behaviour cells also ran but are not part of this release.
- Post hoc (not part of the frozen run): the adjusted mix in 12 targeted cells (R and C at
  w = 0, 0.5, 1; weak trend 0.20 and 0.00 in R and C; ±2%/yr persistent manager gap in R with
  base and 0.20 trend); and a 12-cell cost follow-up (extra MAN cost +0.5 or +1.0 pp/yr, BNP
  +0.5, DBi +0.3, in R and C at base and 0.20 trend).

## Decision rule
1. Floor: P10 ≥ world equity's P10 in each of 8 cells (R and C at w = 0, 0.5, 1; trend 0.20 in
   R and C at w = 0.5). Trend 0.00 is information only.
2. Main measure: real median at year 30, read with years to target.
3. Close calls: within 5% of the top median, a mix with smaller falls wins only if its P90
   maximum drawdown is ≥5 points shallower or its share of paths falling >50% is ≥10 points
   lower; otherwise both are shown.
4. Report a region, not a single mix. Timing and abandonment results are information only.
"Median max DD" in the headline table is the median over paths of each path's maximum fall of
the real unit price; the rule's drawdown test uses the 90th percentile (the bad tail).

## Design history (what was fixed when)
The protocol was frozen on 2 Nov 2026 and amended only by dated entries. A first run (4 Nov)
used a smaller grid without MAN. After those pre-tax results had been read, amendments added
MAN, gold to the grid (8,008 mixes), weak-trend cells and the 0.20 floor cells; all were logged
before any cell of the second run, which is the run reported here. The weak-trend floor was
motivated by live-index evidence already known at the time. The adjusted mix and the cost
follow-up were designed after the second run's results and were never part of the frozen rule.
