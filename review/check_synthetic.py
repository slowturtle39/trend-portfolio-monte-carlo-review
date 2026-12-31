"""Read-only, bounded checks of the public v3 accounting and trend transforms.

Run: python review/check_synthetic.py
No network, historical inputs, private holdings or large portfolio sweep required.
The fixture is artificial. It cannot reproduce the empirical results.
"""
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model" / "mc" / "v3" / "src"))
from engine_v3 import ASSETS, AI, MONTHS, account_paths
from model_core import era_neutral_trend, manager_excess
from report_v3 import summarize

fixture = json.loads((Path(__file__).with_name("synthetic_fixture.json")).read_text(encoding="utf-8"))
assert fixture["months"] == MONTHS == 360
assert fixture["initial_eur"] == 80000
assert fixture["monthly_contribution_eur"] == 2000

paths = fixture["paths"]
n = len(paths)
weights = np.zeros((1, len(ASSETS)))
weights[0, AI[fixture["asset"]]] = 1.0
returns = np.zeros((n, MONTHS, len(ASSETS)))
inflation = np.zeros((n, MONTHS))
for i, case in enumerate(paths):
    returns[i, :, AI[fixture["asset"]]] = case["monthly_return"]
    if case["first_month_override"] is not None:
        returns[i, 0, AI[fixture["asset"]]] = case["first_month_override"]
    inflation[i, :] = case["monthly_inflation"]

result = account_paths(returns, inflation, weights, ["SYNTH"], trade_cost=0)
for i, case in enumerate(paths):
    expected = [case["expected_terminal_eur"], case["expected_tw_cagr"], case["expected_max_drawdown"]]
    actual = [result["wealth"][i, 0], result["tw_cagr"][i, 0], result["unit_maxdd"][i, 0]]
    np.testing.assert_allclose(actual, expected, rtol=2e-10, atol=1e-8, err_msg=case["name"])
    print(f"PASS {case['name']}: {actual[0]:.2f} EUR; TW CAGR {actual[1]:.6%}; max DD {actual[2]:.6%}")

# Independent first crossing: start-of-month contributions, then return.
balance = float(fixture["initial_eur"])
expected_first = None
for month in range(1, MONTHS + 1):
    balance = (balance + fixture["monthly_contribution_eur"]) * (1 + paths[1]["monthly_return"])
    if balance >= 1e6:
        expected_first = month / 12
        break
assert expected_first is not None
assert np.isclose(result["years"][1, 0, 0], expected_first, atol=1e-6)
assert np.isnan(result["years"][[0, 2, 3], 0, 0]).all()

summary = summarize([result], ["SYNTH"], weights, np.eye(len(ASSETS)))[0]
assert np.isclose(summary["years_to_1m_not_reached_share"], .75)
assert np.isclose(summary["years_to_1m_P50"], expected_first, atol=1e-6)
expected_wealth = [case["expected_terminal_eur"] for case in paths]
assert np.isclose(summary["wealth_P50_EUR"], np.median(expected_wealth))
assert np.isclose(summary["wealth_P10_EUR"], np.quantile(expected_wealth, .1))
print("PASS conditional target-hit statistics and quantiles")

fee = fixture["fee_test"]
fee_result = account_paths(returns[:1], inflation[:1], weights, ["SYNTH"], trade_cost=fee["trade_cost"])
np.testing.assert_allclose([fee_result["wealth"][0, 0], fee_result["fees"][0, 0]],
                           [fee["expected_terminal_eur"], fee["expected_fees_eur"]], rtol=1e-9)
print("PASS purchase and contribution cost accounting")

# Synthetic observations spanning both historical-era boundaries, not market data.
idx = pd.period_range("1997-01", periods=24, freq="M")
panel = pd.DataFrame({"trend_z": np.tile(np.array([-.02, .01, .03, -.01]), 6)}, index=idx)
target = .27
shifted = era_neutral_trend(panel, target)
for mask in (idx < pd.Period("1998-01", "M"), idx >= pd.Period("1998-01", "M")):
    segment = shifted[mask]
    old = panel.trend_z[mask]
    assert np.isclose(segment.mean()/segment.std(ddof=1)*np.sqrt(12), target)
    np.testing.assert_allclose(segment - segment.mean(), old - old.mean(), atol=1e-14)
z, common, own, mean = np.array([-.02, .03]), np.array([.01, -.01]), np.array([-.03, .02]), .002
for sensitivity, variances in (("base", (.30, .35, .35)), ("rho80", (.30, .50, .20))):
    a, b, c = np.sqrt(variances)
    expected = a*z + b*common + c*own + (1-a)*mean
    np.testing.assert_allclose(manager_excess(z, common, own, mean, sensitivity), expected, atol=1e-14)
print("PASS trend mean-shift and manager-noise transform")
print("All synthetic review checks passed. These checks do not validate historical returns, parameter forecasts or production orchestration.")
