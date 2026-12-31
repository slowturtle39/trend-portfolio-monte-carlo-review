# Assumptions and source rationale

Added 30 December 2026 as documentation for the original public v3 results. No input, code, decision rule or reported result has been changed. This is a guide to how the numerical assumptions in [METHODS.md](METHODS.md) were chosen, rather than a new set of capital-market forecasts. The supporting calculations and implementation are in [the core engine](model/mc/v3/src/engine_v3.py); [DATA_AND_CODE.md](DATA_AND_CODE.md) explains what can and cannot be reproduced from the public release.

**Reading the inputs:** a historical estimate, a forward-looking forecast, a calculation based on a dated observation, and a modelling choice are not the same kind of evidence. Where an assumption is a judgement rather than an estimate obtained from research, that is stated below.

## 1. Expected returns and uncertainty

The simulation has three return-level cases. The parameter `w` is the weight on the forward-looking anchor: 0 (history), 0.5 (equal blend), or 1 (forward). The blend is a sensitivity experiment, not an empirically estimated optimal forecast weight.

| Input | Historical anchor (w=0) | Equal blend (w=0.5) | Forward anchor (w=1) | Per-path input uncertainty |
|---|---:|---:|---:|---:|
| World equity, annual real geometric return | 5.3% | 4.55% | 3.8% | SD 1.5 percentage points |
| EUR cash, annual real return | 1.24% | 0.87% | 0.50% | SD 0.5 percentage points |
| Trend, annual net excess-return Sharpe | 0.49 | 0.395 | 0.30 | SD 0.15 |
| Gold, annual excess-return Sharpe | 0.27 | 0.195 | 0.12 | SD 0.15 |
| NTSG bond-futures excess return | Historical proxy | Blend | 1.36% | SD 1 percentage point |
| Long US Treasury excess return (DTEH) | Historical proxy | Blend | 1.78% | SD 1.5 percentage points |
| Long euro-area bond excess return (EUR25, add-on) | Historical proxy | Blend | 1.48% | SD 1.5 percentage points |
| Fraction of historical equity-factor premium retained | 100% | 71% | 42% | Uniform ±30 percentage points |

Equity and cash are real annual return-level targets before the relevant instrument fee. The trend assumption is a **net excess Sharpe**, not a total return or a Sharpe for the stacked equity fund. Bond excess return is above cash, not the total bond return. These are inputs to the model, not predictions of the output CAGR.

### Equity and cash

The historical equity and cash values are the original panel-based calibrations. The forward equity anchor is the rounded equal-weight average of two practitioner forecasts external to this project:

- [Robeco, *5-Year Expected Returns 2026–2030* (September 2025), Table 1.1, p. 11](https://www.robeco.com/files/docm/docu-2025-robeco-5-year-expected-returns-the-stale-renaissance.pdf#page=11). Developed equity forecast 6.0% nominal in EUR, against 2.5% inflation: about 3.4% real using compound inflation adjustment.
- [AQR, *2026 Capital Market Assumptions for Major Asset Classes* (estimates dated December 2025), Exhibit 3A and Appendix A1](https://www.aqr.com/Insights/Research/Alternative-Thinking/2026-Capital-Market-Assumptions-for-Major-Asset-Classes). Global developed equity real forecast 4.2%. Used as an approximate cross-market anchor, not a fully currency-matched estimate for this specific portfolio.

The mean of 3.4% and 4.2% is 3.8%. Both forecasts concern a substantially shorter horizon than 30 years; both come from asset managers and neither is an independent validation of this simulation. Robeco's EUR cash forecast of 3.0% nominal and inflation forecast of 2.5% imply about 0.5% real; AQR's Exhibit 7 also estimates 0.5% real EUR cash.

### Managed futures

The range deliberately spans historical reconstruction and weaker observed investable strategies. It is not based on assuming that a gross century-long trend backtest is directly attainable by a UCITS investor.

- [Guillaume Flament, *Beyond All-Equity: Levered Diversification over the Lifecycle*](https://ssrn.com/abstract=7378059), September 2026 working paper, Table I: reconstructed long-run trend Sharpe 0.49; the public replication series is used as the historical trend input. The reconstruction was also compared with live CTA indexes: their 2000–2025 Sharpe estimates were around 0.27–0.30. The original 22 September manuscript reported a weaker 2010–2025 index range of 0.18–0.24; the subsequent SSRN revision retains the long-period comparison but no longer prints the shorter-period Sharpe range. See the [author's replication repository](https://github.com/GF-boop/beyond-stocks). The reconstruction is not an observed fund record.
- [Babu, Hoffman, Levine, Ooi, Schroeder and Stamelos, *You Can't Always Trend When You Want* (2020)](https://www.aqr.com/Insights/Research/Journal-Article/You-Cant-Always-Trend-When-You-Want), footnote 2: SG Trend Sharpe was 0.05 over 2010–2018, compared with 0.28 since index inception through 2018. The authors explore why trend opportunities were weak; the study does not eliminate the possibility of structural decay.
- [Bhardwaj, Gorton and Rouwenhorst (2014), *Fooling Some of the People All of the Time*](https://doi.org/10.1093/rfs/hhu040) provides a further caution about the gap between a CTA strategy's gross theoretical returns and investors' realized net returns. [Hurst, Ooi and Pedersen (2017)](https://doi.org/10.3905/jpm.2017.44.1.015) and [Moskowitz, Ooi and Pedersen (2012)](https://doi.org/10.1016/j.jfineco.2011.11.003) provide historical evidence for the strategy itself, not proof of a particular forward fund-level Sharpe.

The forward centre of 0.30 reflects the longer live-index evidence; it is a judgement, not a point forecast from those papers. A centre of 0.20 was included in the decision-rule floor to represent a weaker live-trend environment. A centre of zero was also tested as a failure-of-premium scenario, but was **not** required to meet the floor. At 12% target trend volatility, the midpoint 0.395 corresponds approximately to 4.74% annual net excess return before additional stacked-fund costs; a 0.20 centre corresponds to 2.4%. This arithmetic is an illustration of the input, not a promised realized return.

The same Sharpe distribution is used for each manager: an annual Sharpe draw with SD 0.15. The historical trend input is scaled to a full-panel 12% annual volatility target, chosen within the 10–15% range documented for the BNP strategy; the same volatility scale is used for all modelled managers. Its two historical eras (1971–1997 and 1998–2025) are separately mean-shifted to the target Sharpe, preserving their within-era return deviations and different volatilities. This avoids assigning an arbitrary permanently stronger premium to one era, but can suppress genuine changes in long-run strategy profitability. The SD and this transformation are design choices, not estimates of manager-specific uncertainty.

### Gold and equity-factor tilts

Gold's historical Sharpe centre (0.27) is the original panel-based calibration. Its forward centre (0.12) is taken from Flament's long-sample Table I; it is a conservative alternative, not a forward gold-price forecast. Historical gold data is converted to EUR, the return level is shifted relative to EUR cash, and a 0.12% annual ETC fee is deducted. Gold has neither a contractual yield nor a guaranteed crisis payoff. See also [Baltussen, Martens and van der Linden, *The Best Defensive Strategies: Two Centuries of Evidence*](https://doi.org/10.1080/0015198X.2025.2602270) for comparative evidence on defensive assets.

The factor premium is the historical excess of the relevant proxy portfolio over the broad equity proxy; it is not the whole equity return. [McLean and Pontiff (2016), *Does Academic Research Destroy Stock Return Predictability?*](https://doi.org/10.1111/jofi.12365), pp. 5–32, estimated a 58% average decline in 97 cross-sectional return predictors following publication. Retaining 42% is a deliberately conservative analogy, not a claim that a particular long-only small-value or momentum fund must lose precisely 58% of its premium. The uniform uncertainty range of ±0.30 is not clipped: values above 100% are possible in the historical and blended cases. Factor substitutions were additional tests, not part of the main seven-asset grid.

### Why use three cases rather than only a historical backtest?

[Rapach, Strauss and Zhou (2010)](https://doi.org/10.1093/rfs/hhp063) and [Welch and Goyal (2008)](https://doi.org/10.1093/rfs/hhm014) illustrate the tension between forecast combinations and the instability of return predictors. [Pástor and Stambaugh (2009 working paper)](https://www.nber.org/papers/w14757) and [Barberis (2000)](https://doi.org/10.1111/0022-1082.00205) motivate treating expected returns as uncertain even at long horizons. None of these papers prescribes the project's 50/50 blend or the chosen input SDs.

Each path has one persistent return-level draw per asset, rather than a new expected-return forecast every month. The monthly deviations and market co-movements come from sampled histories. The normal-draw SDs are also varied jointly in sensitivity tests (0× and 1.5×). These selected distributions are not statistical confidence intervals calibrated from the papers and do not capture every form of parameter uncertainty or structural change.

## 2. Instrument implementation

| Sleeve | Original model treatment | Source and qualification |
|---|---|---|
| EQ | World equity proxy less 0.14%/year | Benchmark/fund-cost approximation; not a claim of exact ACWI tracking |
| SC2X | 1.99× daily-reset approximation, EUR cash financing, 0.45% annual fee; extra spread of 0.20 percentage points in a sensitivity | [DWS KID](https://etf.dws.com/download/asset/b0403fb6-89af-44d7-87b4-0033236f86ca), [MSCI index parameter sheet](https://www.msci.com/indexes/documents/methodology/762398_Summary_20260706.pdf). Additional swap funding spread was not independently established. |
| NTSG | 0.90 equity + 0.60 bond-futures excess + 0.10 cash, less 0.25% annual fee | [WisdomTree methodology](https://www.wisdomtree.eu/en-gb/-/media/eu-media-files/documents/1604/wisdomtree-index-methodology-217.pdf), Global Efficient Core section; [product supplement](https://dataspanapi.wisdomtree.com/pdr/documents/SUPPLEMENT/UCITS/NL/EN-NL/IE00077IIPQ8). Futures duration approximation explained below. |
| DTEH | Long US Treasury excess return scaled by duration, EUR cash, less 0.10% annual fee | [iShares DTEH product documents](https://www.ishares.com/uk/individual/en/products/349958/). Duration input 14.69 years from early October 2026 factsheet; historical proxy duration 11.40 years, giving a scale of about 1.29. Duration changes over time. |
| Trend (DBi and BNP) | Net trend excess, USD and EUR collateral respectively | [iMGP DBi](https://www.imgp.com/imgp-dbi-managed-futures-fund/), [BNP KID](https://docfinder.bnpparibas-am.com/api/files/3077fda6-737c-4908-8a30-cf7fc744777e/512). Equal capital allocation in the generic standalone trend sleeve; real strategy implementations differ. |
| MAN / MAET | Approximately one equity exposure plus one risk-targeted trend exposure, with EUR hedge carry approximation | [Man product documents](https://www.man.com/products/man-active-trend-enhanced-ucits-etf-i-h-eur). 1.69% annual modelled cost, common expected net-return assumption with Winton. |
| GOLD | EUR gold proxy less 0.12% annual fee | [WisdomTree physical gold ETC](https://www.wisdomtree.eu/pl-pl/products/ucits-etfs-unleveraged-etps/commodities/wisdomtree-core-physical-gold). Not a UCITS fund. |

The equity series is MSCI World-like rather than the exact Scalable ACWI benchmark. For SC2X, the monthly leveraged return uses daily variance from the underlying proxy: approximately `(1+r)^L × exp(−(L²−L)×v/2) − 1 − (L−1)×cash − fees`, with L=1.99, monthly equity return r and within-month daily log-return variance v. This is not an exact replay of SC2X fund NAV or the index's daily leverage rule. It avoids applying leverage to monthly returns without accounting for daily compounding, but high-volatility tail behaviour and actual swap execution remain approximate.

### NTSG bond markets and duration

The historical proxy includes the four currency groups actually present in NTSG's June 2026 holdings. Reconstructing the currency shares from the [30 June 2026 WisdomTree semiannual report](https://dataspanapi.wisdomtree.com/pdr/documents/SEMI_ANNUAL_REPORT/UCITS/NL/EN-NL/IE00077IIPQ8), schedule of investments pp. 481–482, gives approximately 79.2% USD, 11.0% EUR, 6.5% JPY and 3.3% GBP of futures notional. The simulation uses rounded weights 0.79, 0.11, 0.065 and 0.03, normalised over available series. The actual fund uses a maturity ladder; the proxy uses each currency's 10-year series, reweighting available series when a historical series is missing. The duration multiplier is 1.0, with 0.7 and 1.3 tested; the fund's exact duration was not established.

The **forward** bond-return anchor is a separate calculation, based on the 30 September 2026 observation date:

- NTSG: weighted US and German 10-year yields minus their respective short rates, in the ratio 79:11, rounded to 1.36%. Japan and the UK were omitted **only in this forward-anchor calculation**, because usable same-date cash/yield inputs were not obtained.
- DTEH: 5.68% issuer yield-to-worst input minus USD SOFR, producing 1.78% excess.
- EUR25 add-on: German 30-year yield minus EUR cash = 1.48% excess; historical duration scaled from 7.45 to 18.10 years.

Exact official data-series URLs, observation vintage and hashes are in the [source manifest](model/mc/v3/data/SOURCE_MANIFEST.json), and the arithmetic is in [data_v32.py](model/mc/v3/src/data_v32.py). Yield minus cash is only a simple excess-return anchor; it ignores roll-down, future yield changes and other implementation effects. The historical maturities, currency mix and current yield curve are not interchangeable.

### Manager diversification and stacked costs

A separate empirical exercise used monthly USD net total-return proxies for five distinct live programmes (US DBMF, Winton Trend, AQR AQMIX, KMLM and Simplify CTA). Over their 54 common months, April 2022–September 2026, the mean of ten pairwise correlations was 0.654 (range 0.513–0.805). This was calculated from adjusted market prices for the listed/traded series and Winton's issuer monthly-return report; no underlying price histories are redistributed. Sources for programme identities and published performance: [DBMF](https://www.imgp.com/imgp-dbi-managed-futures-fund/), [Winton monthly report](https://cdn.winton.com/pdfs/WTFU-Retail-Monthly-Report.pdf), [AQR](https://www.aqr.com/), [KMLM](https://kraneshares.com/etf/kmlm/) and [CTA](https://www.simplify.us/etfs/cta-simplify-managed-futures-strategy-etf).

DBi and US DBMF were not counted as separate managers. The recent BNP record was too short to enter this common-window measurement. The estimate is sample-dependent, particularly in equity-crash months, and does not establish a stable population correlation or the correlation of every newer UCITS fund.

The frozen model represents each manager's monthly excess return as a combination of the historical trend proxy, an additional common random component and an independent manager-specific random component, plus a mean correction. The respective variance weights are 0.30, 0.35 and 0.35; the target cross-manager correlation is 0.65. The 0.80 sensitivity increases the common component to 0.50 and reduces the independent component to 0.20. The choice to preserve a correlation of about 0.55 with the historical proxy was informed by measured longer-history manager/proxy correlations around 0.25–0.65; this does not calibrate all tail dependencies. The post-hoc persistent ±2 percentage-point annual return-gap test is a separate implementation sensitivity. Independent statistical variation is not shorthand for all manager or operational risk: process changes, closures, capacity, collateral and execution differences are not fully modelled.

The MAN/MAET cost input of 1.69% was a **shared modelling assumption** with [Winton Trend Enhanced Global Equity](https://www.wintonucits.com/trend-enhanced-global-equity), based on Winton's July 2026 I-P class cost disclosures (1.17% recurring costs plus 0.52% estimated transactions). It is not an assertion that MAN's true costs will equal Winton's. Man's October 2026 KID for the I H USD share class (used as a cost cross-check) disclosed about 0.97% recurring costs and an estimated 1.27% transaction cost, roughly 2.24% combined. Since the modelled net trend premium already embeds a cost convention of about 0.80%, the extra deduction for the stacked instrument is 1.69% − 0.80% = 0.89% of NAV/year. Treating the two stacked managers identically in expected net return avoids ranking them on an unverified performance advantage but is itself a simplifying assumption. Higher-cost post-hoc cells add 0.5 or 1.0 percentage points to MAN, plus separate BNP and DBi cost increases. See [RESULTS.md](RESULTS.md). Financing, spreads and KID transaction estimates are not equivalent, and the 1.69% is not a guaranteed complete realized cost.

Trading cost of 0.25% per transaction (one-way, with 0.10% and 0.50% sensitivity) was a design choice informed by dated retail bid/ask spread observations. It is not a broker-specific quote or the annual fund fee. The model routes contributions to currently underweight sleeves; annual rebalancing and 25% relative weight bands are alternative design cases.

## 3. Research design and interpretation limits

- Historical dependence: [Politis and Romano (1994), *The Stationary Bootstrap*](https://doi.org/10.1080/01621459.1994.10476870) motivates joint-block resampling rather than independent monthly draws. The R world uses a 36-month average block, with 12 and 120 months tested. The C world uses 120-month average country blocks, informed by the long-horizon international lifecycle work of [Anarkulova, Cederburg and O'Doherty](https://doi.org/10.2139/ssrn.4590406). JST annual data (from [the Macrohistory Database](https://www.macrohistory.net/database/) and the Flament replication) provide country variation. Trend, gold and FX remain from mapped panel months; C is not a full independently observed multi-asset history for each country.
- Overfitting: [Bailey, Borwein, López de Prado and Zhu, *The Probability of Backtest Overfitting*](https://doi.org/10.21314/jcf.2016.322) motivates the CSCV diagnostic on static synchronous historical grid outcomes. It is a warning about selection instability, not validation of the simulation or an estimate of every form of overfitting. The deterministic country and paired stress tests are not independent samples or probability estimates.
- The floor, median-ranking rule, 5% near-tie band, and drawdown thresholds are explicit experimental choices reflecting the objective of accumulation with a preference for lower downside risk. They are not optimal weights prescribed by a paper. The 30-year horizon, monthly cash flows and reporting currency define this exercise. They do not model retirement withdrawals, and the public headline results are before personal tax.
- Contribution-only rebalancing lets actual exposure drift over time. Reported time-weighted geometric growth and unit-price drawdowns separate performance from the contributions, while wealth and target-hit measures include them. A median time to the target among paths that reach it is conditional; it must be read with the probability of reaching it.
- Public results are extracts of the original run; the curated code was not re-executed after release. Third-party historical input files and the original private research archive are not distributed. This appendix provides source references and original methodological descriptions, not copies of papers, source tables or proprietary return histories.

For the study setup and what was decided before versus after inspecting results, see [METHODS.md](METHODS.md). For related papers, see [BIBLIOGRAPHY.md](BIBLIOGRAPHY.md); for limitations, see [LIMITATIONS.md](LIMITATIONS.md).
