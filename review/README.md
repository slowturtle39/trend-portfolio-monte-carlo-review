# Bounded research-review fixture

From the repository root, with Python, NumPy and pandas available:

```sh
python review/check_synthetic.py
```

This runs the exact published v3 account-accounting and trend-transform functions against four artificial 360-month paths specified in `synthetic_fixture.json`. The inputs and expected values are hand-constructed or independently calculated from closed-form arithmetic. No historical market series, private comparator weights, broker access or network connection is needed.

Checks cover no-return contributions, a constant-return annuity, an immediate drawdown, inflation-matched returns, initial/contribution transaction costs, conditional target-hit statistics, quantiles, era-neutral trend mean shifts, and the manager noise transformation. The ordinary account simulation has always used a 360-month horizon. The fixture is a deterministic check, not an investment simulation result.

Verified on Python 3.14 with NumPy 2.4.4 and pandas 3.0.2. All checks passed.

## What this does not establish

It does not reproduce the original 50,000-path historical simulation, validate the market data or expected premiums, exercise every scenario or tax rule, or provide a deployable portfolio tool. The frozen research methodology and actual result extracts remain available in the repository. The large batch runners are reference source; the public entry point deliberately refuses execution. The original CLI bodies can still be inspected as comments. The real inputs, full orchestration, unreleased tax and lifecycle work, and any production infrastructure remain outside this public review release.

This is not a technical copy-protection mechanism: publicly available code can be inspected and adapted, and previous Git revisions remain available. No commercial reuse licence is granted; see the existing licence and attribution notice.
