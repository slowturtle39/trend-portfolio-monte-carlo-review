"""Frozen v2.1 product and account engine. No interpretation or portfolio ranking."""
from pathlib import Path
import zipfile
import re
from functools import lru_cache
import numpy as np
import pandas as pd
from gate_g2 import build_panel

MC = Path(__file__).resolve().parents[1]
ASSETS = ("SC2X", "EQ", "NTSG", "DBI", "BNP", "DTEH", "EUR25", "TEGE", "GOLD", "MA",
          "AVWS", "XDEM", "IWQU", "IWVL")

# [curated release] v2.1 portfolio tables (which included the author's private
# holdings row) and the v2.1 initial-weight helper were removed here; the v3
# engine does not use them.


def _french_monthly(zipname, column, fields=7):
    with zipfile.ZipFile(MC/'data'/zipname) as z:
        raw=z.read(z.namelist()[0]).decode('latin1')
    rows=[]
    for line in raw.splitlines():
        if re.match(r'^\s*\d{6}\s*,',line):
            x=[v.strip() for v in line.split(',')]
            if len(x)==fields:
                rows.append((pd.Period(x[0],freq='M'),float(x[column])/100))
        elif rows: break
    return pd.Series(dict(rows),dtype=float)


FACTOR_INPUTS = {
    'AVWS':('French_US_6_Portfolios_2x3_CSV.zip',
            'French_Developed_6_Portfolios_ME_BE-ME_CSV.zip',3,.0039),
    'XDEM':('French_US_6_Portfolios_ME_Prior_12_2_CSV.zip',
            'French_Developed_6_Portfolios_ME_Prior_12_2_CSV.zip',6,.0025),
    'IWQU':('French_US_6_Portfolios_ME_OP_CSV.zip',
            'French_Developed_6_Portfolios_ME_OP_CSV.zip',6,.0025),
    'IWVL':('French_US_6_Portfolios_2x3_CSV.zip',
            'French_Developed_6_Portfolios_ME_BE-ME_CSV.zip',6,.0025),
}


@lru_cache(None)
def _factor_full(name,hedged=False):
    """Corner minus market before shrinkage, in EUR or USD for S11 hedging."""
    us_file,dev_file,column,_=FACTOR_INPUTS[name]
    us_corner=_french_monthly(us_file,column)
    dev_corner=_french_monthly(dev_file,column)
    us_mkt=_french_monthly('French_US_3_Factors_Monthly_CSV.zip',1,5)+_french_monthly(
        'French_US_3_Factors_Monthly_CSV.zip',4,5)
    dev_mkt=_french_monthly('French_Developed_5_Factors_CSV.zip',1)+_french_monthly(
        'French_Developed_5_Factors_CSV.zip',6)
    all_months=pd.period_range('1971-02','2025-12',freq='M')
    switch=max(pd.Period('1990-07',freq='M'),dev_corner.first_valid_index())
    corner=pd.concat([us_corner.loc[:switch-1],dev_corner.loc[switch:]]).reindex(all_months)
    market=pd.concat([us_mkt.loc[:switch-1],dev_mkt.loc[switch:]]).reindex(all_months)
    if corner.isna().any() or market.isna().any():
        missing=corner[corner.isna()].index.astype(str).tolist()
        raise ValueError(f'{name} French factor source coverage: {missing}')
    # Both USD returns are converted to EUR before their return difference is taken.
    from gate_g2 import build_panel
    full=build_panel()[0]
    f=corner-market if hedged else (corner-market)*(1+full.fx_local_per_usd)
    return f,float(f.mean())


def load_factor(panel,name='AVWS',hedged=False):
    f,mean=_factor_full(name,hedged)
    return f.reindex(panel.index),mean


def scenario_args(scenario):
    d=dict(trend_sharpe=.3,spread=0.,block=36,k=1.,hedged=False,
           annual_rebalance=False,equity_target=None,cpi_contrib=False,
           trade_cost=.001,af=False,factor=.42,rho=.7)
    if scenario in ('S1','S2','S3'): d['trend_sharpe']={'S1':.2,'S2':.1,'S3':0}[scenario]
    if scenario in ('S4','S5'): d['spread']={'S4':.005,'S5':.01}[scenario]
    if scenario=='S6': d['af']=True
    if scenario in ('S7','S8'): d['block']={'S7':12,'S8':60}[scenario]
    if scenario in ('S9','S10'): d['k']={'S9':.7,'S10':1.3}[scenario]
    if scenario=='S11': d['hedged']=True
    if scenario=='S12': d['annual_rebalance']=True
    if scenario in ('S13','S13b'): d['equity_target']={'S13':.034,'S13b':.042}[scenario]
    if scenario=='S14': d['cpi_contrib']=True
    if scenario=='S15': d['trade_cost']=.0025
    if scenario in ('F0','F100'): d['factor']={'F0':0.,'F100':1.}[scenario]
    if scenario=='S16': d['rho']=.5
    if scenario=='J': d.update(trend_sharpe=.1,spread=.01,equity_target=.034)
    return d


@lru_cache(None)
def dteh_duration():
    """OLS excess monthly BM_TLTSIM return on monthly DGS30 yield change."""
    source=MC.parent/'sources'/'data'
    assets=pd.read_csv(source/'all-assets-monthly.csv').query("asset_id=='BM_TLTSIM'").set_index('month')['return']
    cash=pd.read_csv(source/'cash-returns-monthly.csv').set_index('month')['USA']
    yields=pd.read_csv(MC/'data'/'FRED_DGS30.csv')
    yields['month']=yields.iloc[:,0].str[:7]
    y=yields.groupby('month').DGS30.last()
    xy=pd.concat([(assets-cash).rename('excess'),(y.diff()/100).rename('yield_change')],axis=1)
    xy=xy.loc['1977-03':'2025-12'].dropna()
    duration=-np.polyfit(xy.yield_change,xy.excess,1)[0]
    return float(duration),len(xy)


@lru_cache(None)
def eur25_duration():
    """OLS BOND_DEU_10Y excess on German 10-year yield changes."""
    panel=build_panel()[0]
    y=pd.read_csv(MC/'data'/'FRED_IRLTLT01DEM156N.csv')
    y.index=pd.PeriodIndex(y.iloc[:,0].str[:7],freq='M')
    yield_change=pd.to_numeric(y.iloc[:,1],errors='coerce').diff()/100
    xy=pd.concat([panel.BOND_DEU_10Y.rename('excess'),
                  yield_change.rename('yield_change')],axis=1).dropna()
    if len(xy)!=659: raise ValueError('EUR25 German duration regression coverage')
    duration=-np.polyfit(xy.yield_change,xy.excess,1)[0]
    if not np.isfinite(duration) or not 6<=duration<=10:
        raise ValueError(f'EUR25 German duration {duration:.6f} outside required 6–10 years')
    return float(duration),len(xy)


def product_panel(panel, scenario='base', af_return=None, generic_trend=False,
                  factor_names=None):
    a=scenario_args(scenario)
    p=panel.copy()
    fx=p.fx_local_per_usd.to_numpy()
    usd=p.c_usd.to_numpy()
    eur=p.c_eur.to_numpy()
    eq_usd=p.BM_URTHSIM.to_numpy()
    eq=(1+eq_usd)*(1+fx)-1
    if a['equity_target'] is not None:
        real_log=np.log1p(eq)-np.log1p(p.inflation.to_numpy())
        shift=np.log1p(a['equity_target'])/12-real_log.mean()
        eq=np.expm1(np.log1p(eq)+shift)
        eq_usd=np.expm1(np.log1p(eq_usd)+shift)
    if a['hedged']:
        eq=eq_usd-usd+eur
        gold=p.METAL_GOLD.to_numpy()-usd+eur
    else:
        gold=(1+p.METAL_GOLD.to_numpy())*(1+fx)-1
    z=p.trend_z.to_numpy()+(.12*(a['trend_sharpe']-.3)/12)
    shared=z if generic_trend else np.sqrt(a['rho'])*z+(1-np.sqrt(a['rho']))*z.mean()
    # Re-estimation of trend transform within an era or proxy window is caller's responsibility.
    r=np.zeros((len(p),len(ASSETS)),dtype=float)
    L=1.99
    r[:,ASSETS.index('SC2X')]=(1+eq)**L*np.exp(-.5*(L*L-L)*p.daily_log_variance.to_numpy())-1-(L-1)*eur-(.0045+a['spread'])/12
    if a['af']:
        if af_return is None: raise ValueError('S6 requires AF daily recurrence returns')
        r[:,ASSETS.index('SC2X')]=af_return.reindex(p.index).to_numpy()-(.0045+a['spread'])/12
    r[:,ASSETS.index('EQ')]=eq-.0014/12
    rawweights=np.array([.79,.11,.065,.03])
    bonds=p[['BOND_USA_10Y','BOND_DEU_10Y','BOND_JPN_10Y','BOND_GBR_10Y']].to_numpy()
    available=np.isfinite(bonds)
    bond_excess=(np.nan_to_num(bonds)*rawweights).sum(axis=1)/(available*rawweights).sum(axis=1)
    r[:,ASSETS.index('NTSG')]=.9*eq+.6*a['k']*bond_excess+.1*eur-.0025/12
    if a['hedged']:
        r[:,ASSETS.index('DBI')]=eur+shared
        r[:,ASSETS.index('TEGE')]=eq_usd-usd+eur+shared-(.0169-.008)/12
    else:
        r[:,ASSETS.index('DBI')]=(1+usd+shared)*(1+fx)-1
        r[:,ASSETS.index('TEGE')]=(1+eq_usd+shared)*(1+fx)-1-(.0169-.008)/12
    r[:,ASSETS.index('BNP')]=eur+shared
    duration,_=dteh_duration()
    scale=14.69/duration if abs(duration-14.69)>2 else 1.
    r[:,ASSETS.index('DTEH')]=(p.BM_TLTSIM.to_numpy()-usd)*scale+eur-.001/12
    euro_duration,_=eur25_duration()
    r[:,ASSETS.index('EUR25')]=p.BOND_DEU_10Y.to_numpy()*(18.10/euro_duration)+eur-.0007/12
    r[:,ASSETS.index('GOLD')]=gold-.0012/12
    for name in (FACTOR_INPUTS if factor_names is None else factor_names):
        f,mean=load_factor(p,name,hedged=a['hedged'])
        if f.isna().any(): raise ValueError(f'{name} factor coverage')
        r[:,ASSETS.index(name)]=eq+(f.to_numpy()-(1-a['factor'])*mean)-FACTOR_INPUTS[name][3]/12
    ma_file=MC/'data'/'MERFX_adjusted_monthly_1989_2025.csv'
    if ma_file.exists():
        ma=pd.read_csv(ma_file).set_index('month')['return_decimal']
        ma.index=pd.PeriodIndex(ma.index,freq='M')
        m=ma.reindex(p.index).to_numpy()
    else:  # [curated release] optional input; MA column becomes 0 and must not be used
        m=np.full(len(p),np.nan)
    r[:,ASSETS.index('MA')]=np.where(np.isfinite(m),(1+m)*(1+fx)-1,0.)
    out=pd.DataFrame(r,index=p.index,columns=ASSETS)
    out.attrs['fx']=fx
    out.attrs['hedged']=a['hedged']
    out.attrs['rho']=a['rho']
    if (out.drop(columns='MA').isna().any().any() or
        (out.drop(columns='MA') <= -1).any().any()): raise ValueError('Missing or <=-100% product return')
    return out


def indices_stationary(npaths,nmonths,panel_len,mean_block,seed):
    rng=np.random.default_rng(seed)
    out=np.empty((npaths,nmonths),dtype=np.int32)
    out[:,0]=rng.integers(0,panel_len,size=npaths,dtype=np.int32)
    for t in range(1,nmonths):
        new=rng.random(npaths)<1/mean_block
        out[:,t]=np.where(new,rng.integers(0,panel_len,size=npaths,dtype=np.int32),(out[:,t-1]+1)%panel_len)
    return out


# [curated release] v2.1 account functions sim_terminal and sim_paths removed
# (they carried a private starting-balance branch); v3 uses engine_v3.account_paths.


def real_irr(terminal,real_flows,initial=80000.,iterations=16):
    """Annual money-weighted real IRR; solve the start-of-month cash-flow identity."""
    n,t=real_flows.shape
    q=np.power(np.maximum(terminal,1)/(initial+real_flows.sum(axis=1)[:,None]),1/t)
    q=np.clip(q,.5,2.)
    for _ in range(iterations):
        fv=np.full(terminal.shape,initial,dtype=float)
        deriv=np.zeros_like(fv)
        for k in range(t):
            base=fv+real_flows[:,k,None]
            deriv=deriv*q+base
            fv=base*q
        step=(fv-terminal)/deriv
        q_new=np.clip(q-step,.5,2.)
        if np.max(np.abs(q_new-q))<1e-13:
            q=q_new
            break
        q=q_new
    # A failed Newton solve is a gate-level error, never silently an output.
    fv=np.full(terminal.shape,initial,dtype=float)
    for k in range(t): fv=(fv+real_flows[:,k,None])*q
    if np.max(np.abs(fv-terminal)/np.maximum(terminal,1))>1e-9:
        raise ValueError('Money-weighted IRR root did not converge')
    return np.power(q,12)-1
