"""Frozen §7 numerical table columns; no portfolio interpretation."""
import numpy as np
from engine_v3 import ASSETS


def _q(x,ps):
    return [float(v) for v in np.quantile(x,ps)]


def _quantile_band(x,q):
    """Large-sample 2-SE band using empirical local quantile spacing."""
    n=len(x)
    width=max(.01,1.5*np.sqrt(q*(1-q)/n))
    lo=max(0.,q-width);hi=min(1.,q+width)
    a,b=np.quantile(x,[lo,hi])
    se=np.sqrt(q*(1-q)/n)*(b-a)/(hi-lo)
    return float(2*se)


def summarize(outputs,names,weights,covariance):
    wealth=np.concatenate([x['wealth'] for x in outputs])
    irr=np.concatenate([x['irr'] for x in outputs])
    years=np.concatenate([x['years'] for x in outputs])
    dd=np.concatenate([x['unit_maxdd'] for x in outputs])
    underwater=np.concatenate([x['underwater'] for x in outputs])
    exposure=np.concatenate([x['exposure'] for x in outputs])
    turnover=np.concatenate([x['turnover'] for x in outputs])
    fees=np.concatenate([x['fees'] for x in outputs])
    tw=np.concatenate([x['tw_cagr'] for x in outputs])
    names=list(names)
    ref={r:wealth[:,names.index(r)] for r in ('P0','CUR-NOW','A') if r in names}
    marginal=weights@covariance
    variance=(marginal*weights).sum(1)
    rc=np.divide(marginal*weights,variance[:,None],out=np.zeros_like(weights),where=variance[:,None]>0)
    rows=[]
    for i,name in enumerate(names):
        x=wealth[:,i]
        row=dict(mix=name,paths=len(x),wealth_P5_EUR=_q(x,[.05])[0],
                 wealth_P10_EUR=_q(x,[.1])[0],wealth_P25_EUR=_q(x,[.25])[0],
                 wealth_P50_EUR=_q(x,[.5])[0],wealth_P75_EUR=_q(x,[.75])[0],
                 wealth_P95_EUR=_q(x,[.95])[0],wealth_mean_EUR=float(x.mean()),
                 real_IRR_P10=_q(irr[:,i],[.1])[0],
                 real_IRR_P50=_q(irr[:,i],[.5])[0],
                 real_IRR_P90=_q(irr[:,i],[.9])[0],
                 real_TW_CAGR_P50=_q(tw[:,i],[.5])[0],
                 unit_maxDD_P50=_q(dd[:,i],[.5])[0],
                 unit_maxDD_P90=_q(dd[:,i],[.9])[0],
                 underwater_months_P50=_q(underwater[:,i],[.5])[0],
                 underwater_months_P90=_q(underwater[:,i],[.9])[0],
                 turnover_EUR_P50=_q(turnover[:,i],[.5])[0],
                 trading_cost_EUR_P50=_q(fees[:,i],[.5])[0])
        for threshold,j in [('1m',0),('1_5m',1),('2m',2)]:
            achieved=years[:,i,j]
            finite=achieved[np.isfinite(achieved)]
            row[f'years_to_{threshold}_P10']=float(np.quantile(finite,.1)) if len(finite) else None
            row[f'years_to_{threshold}_P50']=float(np.quantile(finite,.5)) if len(finite) else None
            row[f'years_to_{threshold}_not_reached_share']=float(1-len(finite)/len(achieved))
        for threshold in (.4,.5,.6,.7):
            row[f'unit_DD_over_{int(threshold*100)}_share']=float((dd[:,i]>threshold).mean())
        for r,v in ref.items():
            diff=x-v
            row[f'below_{r}_share']=float((diff<0).mean())
            for q,label in [(.1,'P10'),(.5,'P50')]:
                row[f'paired_vs_{r}_{label}_EUR']=_q(diff,[q])[0]
                row[f'paired_vs_{r}_{label}_MC_band_EUR']=_quantile_band(diff,q)
        for yr,j in [(10,0),(20,1),(30,2)]:
            for k,label in enumerate(('equity','trend','bond','SC2X_capital_share')):
                row[f'{label}_Y{yr}_P50']=_q(exposure[:,i,j,k],[.5])[0]
        row['risk_contribution_static_start']={a:float(rc[i,j]) for j,a in enumerate(ASSETS) if weights[i,j]}
        rows.append(row)
    return rows
