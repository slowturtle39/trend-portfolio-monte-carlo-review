"""Frozen protocol v2.1 G2: input coverage, units, FX direction, trend target."""
from pathlib import Path
import json
import re
import zipfile
import numpy as np
import pandas as pd

MC = Path(__file__).resolve().parents[1]
SRC = MC.parent / "sources" / "data"
MONTHS = pd.period_range("1971-02", "2025-12", freq="M")


def fred(name):
    d = pd.read_csv(MC / "data" / f"FRED_{name}.csv")
    return pd.Series(d.iloc[:, 1].to_numpy(dtype=float),
                     index=pd.PeriodIndex(d.iloc[:, 0].str[:7], freq="M"))


def french_daily(name):
    with zipfile.ZipFile(MC / "data" / name) as z:
        raw = z.read(z.namelist()[0]).decode("latin1")
    rows = []
    for line in raw.splitlines():
        if not re.match(r"^\d{8}\s*,", line):
            continue
        x = [v.strip() for v in line.split(",")]
        rows.append((pd.Timestamp(x[0]), (float(x[1]) + float(x[4])) / 100))
    return pd.Series(dict(rows)).sort_index()


def build_panel():
    assets = pd.read_csv(SRC / "all-assets-monthly.csv")
    assets = assets.pivot(index="month", columns="asset_id", values="return")
    assets.index = pd.PeriodIndex(assets.index, freq="M")
    mf = pd.read_csv(SRC / "managed-futures-monthly.csv").set_index("month")
    mf.index = pd.PeriodIndex(mf.index, freq="M")
    cash = pd.read_csv(SRC / "cash-returns-monthly.csv").set_index("month")
    cash.index = pd.PeriodIndex(cash.index, freq="M")
    ge, eu = fred("EXGEUS"), fred("EXUSEU")
    de_cpi, euro_cpi = fred("DEUCPIALLMINMEI"), fred("CP0000EZ19M086NEST")
    fx = pd.Series(index=MONTHS, dtype=float)
    before = MONTHS[MONTHS < pd.Period("1999-01", "M")]
    after = MONTHS[MONTHS >= pd.Period("1999-02", "M")]
    fx.loc[before] = (ge / ge.shift(1) - 1).reindex(before)
    fx.loc[pd.Period("1999-01", "M")] = 1.95583 / eu.loc[pd.Period("1999-01", "M")] / ge.loc[pd.Period("1998-12", "M")] - 1
    fx.loc[after] = (eu.shift(1) / eu - 1).reindex(after)
    cpi = pd.concat([de_cpi[de_cpi.index < pd.Period("1999-01", "M")],
                     euro_cpi[euro_cpi.index >= pd.Period("1999-01", "M")]])
    inflation = pd.Series(index=MONTHS, dtype=float)
    inflation.loc[before] = (de_cpi / de_cpi.shift(1) - 1).reindex(before)
    inflation.loc[MONTHS[MONTHS >= pd.Period("1999-01", "M")]] = (
        euro_cpi / euro_cpi.shift(1) - 1).reindex(MONTHS[MONTHS >= pd.Period("1999-01", "M")])
    usd = cash["USA"].reindex(MONTHS)
    eur = cash["DEU"].reindex(MONTHS)
    eur.loc[MONTHS[MONTHS >= pd.Period("1999-01", "M")]] = cash["EUR"].reindex(MONTHS[MONTHS >= pd.Period("1999-01", "M")])
    raw_tr = (mf["mf_1_6_12_gross_return"] - mf["mf_1_6_12_cash_collateral_return"]).reindex(MONTHS)
    vol = raw_tr.std(ddof=1) * np.sqrt(12)
    z = raw_tr * (.12 / vol)
    z += (.3 * .12 - z.mean() * 12) / 12
    us = french_daily("French_US_3_Factors_Daily_CSV.zip")
    dev = french_daily("French_Developed_3_Factors_Daily_CSV.zip")
    daily = pd.concat([us[us.index < pd.Timestamp("1990-07-01")],
                       dev[dev.index >= pd.Timestamp("1990-07-01")]])
    daily = daily[daily.index.to_period("M").isin(MONTHS)]
    variance = np.log1p(daily).pow(2).groupby(daily.index.to_period("M")).sum().reindex(MONTHS)
    out = pd.DataFrame(index=MONTHS)
    for a in ["BM_URTHSIM", "BM_TLTSIM", "METAL_GOLD", "BOND_USA_10Y", "BOND_DEU_10Y", "BOND_GBR_10Y"]:
        out[a] = assets[a].reindex(MONTHS)
    out["BOND_JPN_10Y"] = assets["BOND_JPN_10Y"].reindex(MONTHS)
    out["fx_local_per_usd"] = fx
    out["inflation"] = inflation
    out["c_usd"] = usd
    out["c_eur"] = eur
    out["trend_z"] = z
    out["daily_log_variance"] = variance
    return out, daily, raw_tr


def check():
    p, daily, raw = build_panel()
    from engine import load_factor,product_panel,dteh_duration,eur25_duration,FACTOR_INPUTS
    factor,factor_mean=load_factor(p)
    products=product_panel(p)
    equity_eur=(1+p.BM_URTHSIM)*(1+p.fx_local_per_usd)-1
    avws_premium=(products.AVWS-equity_eur+.0039/12)
    duration,n_duration=dteh_duration()
    euro_duration,n_euro_duration=eur25_duration()
    factor_checks={}
    for name in FACTOR_INPUTS:
        f,mean=load_factor(p,name)
        premium=products[name]-equity_eur+FACTOR_INPUTS[name][3]/12
        factor_checks[name]={'months':len(f),'full_mean_monthly':float(mean),
                             'modeled_mean_monthly':float(premium.mean()),
                             'target_monthly':float(.42*mean),
                             'missing_months':int(f.isna().sum()),
                             'matches_target':bool(abs(premium.mean()-.42*mean)<1e-12)}
    required = p.drop(columns="BOND_JPN_10Y")
    missing = {k: int(v) for k, v in required.isna().sum().items() if v}
    jpn = p["BOND_JPN_10Y"]
    vol = p.trend_z.std(ddof=1) * np.sqrt(12)
    sharpe = p.trend_z.mean() * 12 / vol
    fx_1999 = float(p.loc[pd.Period("1999-01", "M"), "fx_local_per_usd"])
    expected_jpn_start = str(jpn.first_valid_index())
    per_month = daily.groupby(daily.index.to_period("M")).size()
    data = {
        "panel_months": len(p), "panel_first": str(p.index[0]), "panel_last": str(p.index[-1]),
        "missing_required": missing, "jpn_first": expected_jpn_start,
        "daily_months": len(per_month), "daily_first": str(daily.index[0].date()),
        "daily_last": str(daily.index[-1].date()), "daily_min_days": int(per_month.min()),
        "source_trend_gross_excess_mean_annual": float(raw.mean() * 12),
        "source_trend_gross_excess_vol_annual": float(raw.std(ddof=1) * np.sqrt(12)),
        "trend_net_target_vol": float(vol), "trend_net_target_sharpe": float(sharpe),
        "fx_jan_1999_local_per_usd": fx_1999,
        "fx_feb_1971_local_per_usd": float(p.fx_local_per_usd.iloc[0]),
        "usd_equity_jan_1999": float(p.BM_URTHSIM.loc[pd.Period("1999-01", "M")]),
        "eur_equity_jan_1999": float((1+p.BM_URTHSIM.loc[pd.Period("1999-01", "M")])*(1+fx_1999)-1),
        "return_absmax": float(p[["BM_URTHSIM", "BM_TLTSIM", "METAL_GOLD"]].abs().max().max()),
        "inflation_absmax": float(p.inflation.abs().max()),
        "avws_factor_months":len(factor),
        "avws_full_sample_factor_mean_monthly":float(factor_mean),
        "avws_base_premium_mean_monthly":float(avws_premium.mean()),
        "avws_base_premium_target_monthly":float(.42*factor_mean),
        "bm_tltsim_duration_years":duration,
        "bm_tltsim_duration_regression_months":n_duration,
        "bm_tltsim_excess_return_scale":14.69/duration if abs(duration-14.69)>2 else 1.,
        "eur25_proxy_duration_years":euro_duration,
        "eur25_yield_series":"FRED IRLTLT01DEM156N (Germany 10-year, monthly)",
        "eur25_duration_regression_months":n_euro_duration,
        "eur25_excess_return_scale":18.10/euro_duration,
        "factor_checks":factor_checks,
    }
    passed = (len(p)==659 and not missing and expected_jpn_start=="1989-02"
              and len(per_month)==659 and abs(vol-.12)<1e-12
              and abs(sharpe-.3)<1e-12 and p.fx_local_per_usd.notna().all()
              and p.inflation.notna().all()
              and p[["BM_URTHSIM", "BM_TLTSIM", "METAL_GOLD"]].abs().max().max()<1)
    passed=passed and len(factor)==659 and factor.notna().all() and abs(
        avws_premium.mean()-.42*factor_mean)<1e-12 and duration>0 and 6<=euro_duration<=10
    passed=passed and all(x['months']==659 and x['missing_months']==0 and x['matches_target']
                          for x in factor_checks.values())
    data["pass"] = bool(passed)
    print(json.dumps(data, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    check()
