"""Vectorised v3 products, shared-path worlds and account accounting.

The account dimension is portfolio; the first dimension is common random paths.
All rates are decimal monthly returns unless labelled annual.
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'mc/src'))
from gate_g2 import build_panel
from engine import ASSETS, product_panel, load_factor, FACTOR_INPUTS, dteh_duration, eur25_duration, indices_stationary, real_irr
from model_core import era_neutral_trend, COEFFICIENT_SQUARES, VOL
from country_mapping import primitives, map_year, COUNTRY
from data_v32 import anchors

MONTHS=360
ASSETS=ASSETS+('MAN','MAN_USD','COMM')
AI={name:i for i,name in enumerate(ASSETS)}
YEAR_START=1972
_COUNTRY_CACHE={}
_PRODUCT_CACHE={}


def panel_inputs():
    p=build_panel()[0]
    if len(p)!=659 or str(p.index[0])!='1971-02' or str(p.index[-1])!='2025-12':
        raise ValueError('frozen panel coverage')
    return p


def country_shifts(p):
    """Full 12-month mapped primitives; Spain 2018 remains unavailable."""
    key=(len(p),str(p.index[0]),str(p.index[-1]))
    if key in _COUNTRY_CACHE:return _COUNTRY_CACHE[key]
    base=primitives(p)
    frame=pd.read_csv(COUNTRY).query('1972<=year<=2025')
    names=sorted(frame.country.unique())
    shifts=np.full((len(names),54,12,3),np.nan,dtype=np.float64)
    for k,name in enumerate(names):
        for row in frame[frame.country==name].itertuples(index=False):
            q,_=map_year(base,int(row.year),row)
            raw=base.loc[q.index].to_numpy()
            shifts[k,int(row.year)-YEAR_START]=q.to_numpy()-raw
    _COUNTRY_CACHE[key]=(names,shifts)
    return names,shifts


def world_paths(world,n,seed,p,block=36,named=None,start_year=1972):
    """Return panel indices and additive real-log equity/cash/bond shifts."""
    rng=np.random.default_rng(seed)
    if world=='R':
        first=0 if start_year==1972 else int(p.index.get_loc(pd.Period(f'{start_year}-02','M')))
        ix=indices_stationary(n,MONTHS,len(p)-first,block,seed)+first
        return ix,np.zeros((n,MONTHS,3),dtype=np.float64),None
    if world=='N':
        if named is None: raise ValueError('named history required')
        name,start=named
        names,shifts=country_shifts(p);k=names.index(name)
        years=np.repeat(np.arange(start,start+30),12)
        months=np.tile(np.arange(12),30)
        q=shifts[k,years-YEAR_START,months]
        if not np.isfinite(q).all(): raise ValueError('named history has missing year')
        dates=pd.period_range(f'{start}-01',periods=MONTHS,freq='M')
        ix=p.index.get_indexer(dates)
        if (ix<0).any():raise ValueError('named history panel gap')
        return np.broadcast_to(ix,(n,MONTHS)).copy(),np.broadcast_to(q,(n,MONTHS,3)).copy(),name
    if world!='C':raise ValueError(world)
    names,shifts=country_shifts(p)
    ix=np.empty((n,MONTHS),dtype=np.int32)
    delta=np.empty((n,MONTHS,3),dtype=np.float64)
    country=np.empty(n,dtype=np.int16)
    year=np.empty(n,dtype=np.int16)
    remaining=np.zeros(n,dtype=np.int16)
    meta_country=np.empty((n,MONTHS//12),dtype=np.int16)
    meta_year=np.empty((n,MONTHS//12),dtype=np.int16)
    for t in range(0,MONTHS,12):
        redraw=remaining<=0
        redraw|=(country==names.index('Spain')) & (year==2018) if t else False
        count=int(redraw.sum())
        if count:
            country[redraw]=rng.integers(len(names),size=count)
            year[redraw]=rng.integers(start_year,2026,size=count)
            remaining[redraw]=rng.geometric(12/block,size=count)
        # A Spain block ends immediately before its missing 2018 year.
        spain=(country==names.index('Spain')) & (year==2018)
        while spain.any():
            count=int(spain.sum())
            country[spain]=rng.integers(len(names),size=count)
            year[spain]=rng.integers(start_year,2026,size=count)
            remaining[spain]=rng.geometric(12/block,size=count)
            spain=(country==names.index('Spain')) & (year==2018)
        meta_country[:,t//12]=country
        meta_year[:,t//12]=year
        for m in range(12):
            ix[:,t+m]=(year-1971)*12+m-1
            delta[:,t+m]=shifts[country,year-YEAR_START,m]
        year=np.where(year==2025,start_year,year+1)
        remaining-=1
    if (ix<0).any() or not np.isfinite(delta).all():raise ValueError('country world mapping incomplete')
    return ix,delta,dict(country_names=names,country=meta_country,year=meta_year)


def _draw(rng,center,sd,n,scale=1.):
    return center+rng.normal(0,sd*scale,n)


def make_products(p,ix,delta,w,seed,sd_scale=1.,spread=0.,rho='base',k=1.,world='R',deterministic=False,
                  trend_center=None,z_override=None,comm_zero_excess=False):
    """Path-specific v3 products. Full-panel means are fixed before event slicing."""
    n,tmax=ix.shape
    rng=np.random.default_rng(seed)
    key=(len(p),str(p.index[0]),str(p.index[-1]))
    if key not in _PRODUCT_CACHE:
        _PRODUCT_CACHE[key]=(anchors(),product_panel(p,factor_names=list(FACTOR_INPUTS)))
    a,base=_PRODUCT_CACHE[key]
    nominal=np.empty((n,tmax,len(ASSETS)),dtype=np.float64)
    nominal[:,:,:len(base.columns)]=np.asarray(base)[ix]
    fx=p.fx_local_per_usd.to_numpy()[ix]
    infl=p.inflation.to_numpy()[ix]
    usd=p.c_usd.to_numpy()[ix]
    eur0=p.c_eur.to_numpy()[ix]
    eq0=(1+p.BM_URTHSIM.to_numpy()[ix])*(1+fx)-1
    full_eq=(1+p.BM_URTHSIM)*(1+p.fx_local_per_usd)-1
    full_eq_mean=float((np.log1p(full_eq)-np.log1p(p.inflation)).mean())
    cash_mean=float((np.log1p(p.c_eur)-np.log1p(p.inflation)).mean())
    weights=np.array([.79,.11,.065,.03])
    bonds=p[['BOND_USA_10Y','BOND_DEU_10Y','BOND_JPN_10Y','BOND_GBR_10Y']].to_numpy()
    bond0=(np.nan_to_num(bonds)*weights).sum(1)/(np.isfinite(bonds)*weights).sum(1)
    bond_mean=float(np.log1p(bond0).mean())
    pool_shift=np.zeros(3)
    if world in ('C','N'):
        _,mapped=country_shifts(p)
        years=p.index>=pd.Period('1972-01','M')
        raw=np.stack((np.log1p(full_eq)-np.log1p(p.inflation),
                      np.log1p(p.c_eur)-np.log1p(p.inflation),
                      np.log1p(bond0)),axis=1)[years].reshape(54,12,3)
        pooled=np.nanmean(raw[None,:,:,:]+mapped,axis=(0,1,2))
        pool_shift=pooled-np.array([full_eq_mean,cash_mean,bond_mean])
    eq_target=(1-w)*.053+w*.038
    eq_level=_draw(rng,eq_target,.015,n,sd_scale)
    eq=np.expm1(np.log1p(eq0)+delta[:,:,0]+(np.log1p(eq_level)/12-full_eq_mean-pool_shift[0])[:,None])
    cash_target=(1-w)*.0124+w*.005
    cash_level=_draw(rng,cash_target,.005,n,sd_scale)
    eur=np.expm1(np.log1p(eur0)+delta[:,:,1]+(np.log1p(cash_level)/12-cash_mean-pool_shift[1])[:,None])
    bond_target=(1-w)*np.expm1(12*bond_mean)+w*a['ntsg_excess']
    bond_level=_draw(rng,bond_target,.01,n,sd_scale)
    bond=np.expm1(np.log1p(bond0[ix])+delta[:,:,2]+(np.log1p(bond_level)/12-bond_mean-pool_shift[2])[:,None])
    nominal[:,:,AI['EQ']]=eq-.0014/12
    L=1.99
    variance=p.daily_log_variance.to_numpy()[ix]
    nominal[:,:,AI['SC2X']]=(1+eq)**L*np.exp(-.5*(L*L-L)*variance)-1-(L-1)*eur-(.0045+spread)/12
    nominal[:,:,AI['NTSG']]=.9*eq+.6*k*bond+.1*eur-.0025/12
    for name,sd,anchor in [('DTEH',.015,a['dteh_excess']),('EUR25',.015,a['eur25_excess'])]:
        j=AI[name]
        excess0=np.asarray(base)[ix,j]-eur0+(.001 if name=='DTEH' else .0007)/12
        full_excess=np.asarray(base)[:,j]-p.c_eur.to_numpy()+(.001 if name=='DTEH' else .0007)/12
        if (1+full_excess<=0).any():raise ValueError(name+' excess <= -100%')
        hist_mean=float(np.log1p(full_excess).mean())
        target=(1-w)*np.expm1(12*hist_mean)+w*anchor
        level=_draw(rng,target,sd,n,sd_scale)
        scale=(14.69/dteh_duration()[0] if name=='DTEH' else 18.10/eur25_duration()[0])
        long_pool_shift=0.
        if world in ('C','N'):
            years=p.index>=pd.Period('1972-01','M')
            long_pool_shift=float(np.nanmean(np.log1p(full_excess)[years].reshape(1,54,12)
                                              +scale*mapped[:,:,:,2])-hist_mean)
        adjusted=np.expm1(np.log1p(excess0)+scale*delta[:,:,2]+(np.log1p(level)/12-hist_mean-long_pool_shift)[:,None])
        nominal[:,:,j]=adjusted+eur-(.001 if name=='DTEH' else .0007)/12
    trend_target=(1-w)*.49+w*.30 if trend_center is None else trend_center
    z=era_neutral_trend(p,trend_target).to_numpy()
    zmean=float(z.mean())
    trend_draw=_draw(rng,trend_target,.15,n,sd_scale)
    zpath=(z[ix] if z_override is None else z_override)+((trend_draw-trend_target)*VOL/12)[:,None]
    aa,cc,dd=np.sqrt(COEFFICIENT_SQUARES[rho])
    normal_sd=VOL/np.sqrt(12)
    shared=np.zeros((n,tmax)) if deterministic else rng.normal(0,normal_sd,(n,tmax))
    own=np.zeros((n,tmax,3)) if deterministic else rng.normal(0,normal_sd,(n,tmax,3))
    managers=aa*zpath[:,:,None]+cc*shared[:,:,None]+dd*own+(1-aa)*zmean
    nominal[:,:,AI['DBI']]=(1+usd+managers[:,:,0])*(1+fx)-1
    nominal[:,:,AI['BNP']]=eur+managers[:,:,1]
    nominal[:,:,AI['TEGE']]=(1+(1+eq)/(1+fx)-1+managers[:,:,2])*(1+fx)-1-(.0169-.008)/12
    # A separate stream preserves every first-run product draw for gate V9.
    man_rng=np.random.default_rng(seed+7_690_013)
    man_own=np.zeros((n,tmax)) if deterministic else man_rng.normal(0,normal_sd,(n,tmax))
    man_trend=aa*zpath+cc*shared+dd*man_own+(1-aa)*zmean
    eq_usd=(1+eq)/(1+fx)-1
    nominal[:,:,AI['MAN']]=eq_usd+man_trend+(eur0-usd)-(.0169-.008)/12
    nominal[:,:,AI['MAN_USD']]=(1+eq_usd+man_trend)*(1+fx)-1-(.0169-.008)/12
    gold0=(1+p.METAL_GOLD.to_numpy()[ix])*(1+fx)-1
    full_gold=(1+p.METAL_GOLD)*(1+p.fx_local_per_usd)-1
    gold_target=(1-w)*.27+w*.12
    gold_draw=_draw(rng,gold_target,.15,n,sd_scale)
    gold_mean=float((np.log1p(full_gold)-np.log1p(p.inflation)).mean())
    gold_vol=float((np.log1p(full_gold)-np.log1p(p.c_eur)).std(ddof=1)*np.sqrt(12))
    shift=(np.log1p(cash_level)/12+gold_draw*gold_vol/12-gold_mean)[:,None]
    nominal[:,:,AI['GOLD']]=np.expm1(np.log1p(gold0)+shift)-.0012/12
    factor_m=(1-w)+w*.42
    factor_share=(np.full(n,factor_m) if deterministic else rng.uniform(factor_m-.30,factor_m+.30,n))
    for name in FACTOR_INPUTS:
        f,mean=load_factor(p,name)
        nominal[:,:,AI[name]]=eq+f.to_numpy()[ix]-(1-factor_share[:,None])*mean-FACTOR_INPUTS[name][3]/12
    from comm_v3 import comm_panel
    comm_source,comm_info=comm_panel()
    if comm_zero_excess and (world!='R' or w!=.5):
        raise ValueError('COMM zero-excess sensitivity is R w=0.5 only')
    observed_mean=comm_info['filled_monthly_excess']
    observed_annual=np.expm1(12*np.log1p(observed_mean))
    comm_target_annual=(1-w)*observed_annual+w*.03
    if comm_zero_excess:comm_target_annual=0.
    # Separate stream leaves every pre-COMM product draw unchanged for V9.
    comm_rng=np.random.default_rng(seed+8_390_017)
    comm_level=(np.full(n,comm_target_annual) if deterministic else
                comm_rng.normal(comm_target_annual,.02*sd_scale,n))
    comm_monthly_level=np.expm1(np.log1p(comm_level)/12)
    comm_excess=comm_source[ix]+(comm_monthly_level-observed_mean)[:,None]
    # EUR collateral plus USD-denominated excess P&L converted at monthly FX.
    nominal[:,:,AI['COMM']]=eur+comm_excess*(1+fx)-.0019/12
    if (nominal[:,:,AI['MA']]<=-1).any():raise ValueError('MA path invalid')
    if (np.asarray(nominal)<=-1).any() or not np.isfinite(nominal).all():
        raise ValueError('invalid product return')
    return nominal,infl,dict(eq_level=eq_level,cash_level=cash_level,bond_level=bond_level,
                              trend_sharpe=trend_draw,gold_sharpe=gold_draw,factor_share=factor_share,
                              comm_excess_level=comm_level,comm_fill=comm_info['fill_label'])


def weight_matrix(mixes):
    """Expand the §5 trend sleeve into the default equal DBi/BNP managers."""
    names=list(mixes)
    weights=np.zeros((len(names),len(ASSETS)),dtype=np.float64)
    for i,name in enumerate(names):
        for sleeve,value in mixes[name].items():
            if sleeve=='TR':
                weights[i,AI['DBI']]+=value/2
                weights[i,AI['BNP']]+=value/2
            else:weights[i,AI[sleeve]]+=value
    if not np.allclose(weights.sum(1),1,atol=1e-12):raise ValueError('weights do not sum to one')
    return names,weights


def account_paths(returns,inflation,weights,names,trade_cost=.0025,
                  rebalance='contributions',cpi_contrib=False,k=1.,terminal_only=False,
                  abandon=None,timing_signal=None,vol_scale=None):
    """§1/§7 accounts; no personal tax in this base engine.

    Initial purchase and each contribution are charged once. Sales, when a
    rebalance is requested, use the same one-way cost on gross traded euros.
    """
    n,months,na=returns.shape
    nm=len(names)
    if months!=MONTHS or na!=len(ASSETS):raise ValueError('path shape')
    h=np.broadcast_to(weights[None,:,:],(n,nm,na)).copy()*80000/(1+trade_cost)
    fees=np.full((n,nm),80000-80000/(1+trade_cost))
    turnover=np.full((n,nm),80000/(1+trade_cost))
    units=np.full((n,nm),80000.)
    cpi=np.ones(n)
    flows=np.empty((n,months),dtype=np.float64)
    peak_unit=np.ones((n,nm))
    maxdd=np.zeros((n,nm))
    underwater=np.zeros((n,nm),dtype=np.int16)
    maxunder=np.zeros((n,nm),dtype=np.int16)
    years=np.full((n,nm,3),np.nan,dtype=np.float32)
    thresholds=np.array([1e6,1.5e6,2e6])
    exposure=np.empty((n,nm,3,4),dtype=np.float32)
    abandoned=np.zeros((n,nm),dtype=bool)
    timing_off=np.zeros((n,nm),dtype=bool)
    target=np.broadcast_to(weights[None,:,:],h.shape).copy()
    eq_target=np.broadcast_to(weights[None,:,:],h.shape).copy()
    eq_target[:,:,AI['EQ']]+=eq_target[:,:,AI['SC2X']]
    eq_target[:,:,AI['SC2X']]=0.
    p0_target=np.zeros_like(target);p0_target[:,:,AI['EQ']]=1.
    for t in range(months):
        value=h.sum(2)
        preprice=value/units
        contribution=2000*cpi if cpi_contrib else np.full(n,2000.)
        flows[:,t]=contribution/cpi
        short=np.maximum(target*(value+contribution[:,None])[:,:,None]-h,0.)
        shortsum=short.sum(2,keepdims=True)
        fraction=np.divide(short,shortsum,out=np.zeros_like(short),where=shortsum>0)
        if (shortsum==0).any():
            fraction=np.where(shortsum>0,fraction,target)
        buy=(contribution/(1+trade_cost))[:,None,None]*fraction
        h+=buy
        units+=contribution[:,None]/preprice
        fees+=(contribution-contribution/(1+trade_cost))[:,None]
        turnover+=(contribution/(1+trade_cost))[:,None]
        h*=1+returns[:,t,None,:]
        if rebalance in ('annual','band') and (t+1)%12==0:
            value=h.sum(2)
            if rebalance=='band':
                actual=h/value[:,:,None]
                trigger=(np.abs(actual-target)>target*.25).any(2)
            else:trigger=np.ones((n,nm),dtype=bool)
            newvalue=value.copy()
            for _ in range(6):
                desired=target*newvalue[:,:,None]
                newvalue=value-trade_cost*np.abs(desired-h).sum(2)
            desired=target*newvalue[:,:,None]
            gross=np.abs(desired-h).sum(2)
            h=np.where(trigger[:,:,None],desired,h)
            fees+=np.where(trigger,trade_cost*gross,0.)
            turnover+=np.where(trigger,gross,0.)
        cpi*=1+inflation[:,t]
        nominal=h.sum(2)
        real=nominal/cpi[:,None]
        unit=(nominal/units)/cpi[:,None]
        peak_unit=np.maximum(peak_unit,unit)
        maxdd=np.maximum(maxdd,1-unit/peak_unit)
        underwater=np.where(unit>=peak_unit*(1-1e-12),0,underwater+1)
        maxunder=np.maximum(maxunder,underwater)
        switch=np.zeros((n,nm),dtype=bool)
        if abandon is not None:
            new=(1-unit/peak_unit>=abandon)&~abandoned
            abandoned|=new
            switch|=new
            target=np.where(abandoned[:,:,None],p0_target,target)
        if timing_signal is not None:
            desired=np.broadcast_to(timing_signal[:,t,None],(n,nm)) & ~abandoned
            change=desired!=timing_off
            timing_off=desired
            switch|=change
            target=np.where(timing_off[:,:,None],eq_target,
                            np.where(abandoned[:,:,None],p0_target,weights[None,:,:]))
        if switch.any():
            value=h.sum(2)
            newvalue=value.copy()
            for _ in range(6):
                desired=target*newvalue[:,:,None]
                newvalue=value-trade_cost*np.abs(desired-h).sum(2)
            desired=target*newvalue[:,:,None]
            gross=np.abs(desired-h).sum(2)
            h=np.where(switch[:,:,None],desired,h)
            fees+=np.where(switch,trade_cost*gross,0.)
            turnover+=np.where(switch,gross,0.)
            nominal=h.sum(2)
            real=nominal/cpi[:,None]
            unit=(nominal/units)/cpi[:,None]
            maxdd=np.maximum(maxdd,1-unit/peak_unit)
            underwater=np.where(unit>=peak_unit*(1-1e-12),0,np.maximum(underwater,1))
            maxunder=np.maximum(maxunder,underwater)
        if vol_scale is not None:
            scale=vol_scale[:,t,None]
            value=h.sum(2)
            sc=AI['SC2X'];eqi=AI['EQ']
            pair=h[:,:,sc]+h[:,:,eqi]
            desired_sc=np.minimum(weights[None,:,sc]*scale*value,pair)
            trade=np.abs(desired_sc-h[:,:,sc])
            pair_after=pair-2*trade_cost*trade
            desired_sc=np.minimum(weights[None,:,sc]*scale*(value-2*trade_cost*trade),pair_after)
            trade=np.abs(desired_sc-h[:,:,sc])
            h[:,:,sc]=desired_sc
            h[:,:,eqi]=pair-2*trade_cost*trade-desired_sc
            fees+=2*trade_cost*trade
            turnover+=2*trade
            target=np.broadcast_to(weights[None,:,:],h.shape).copy()
            target[:,:,sc]=weights[None,:,sc]*scale
            target[:,:,eqi]=weights[None,:,eqi]+weights[None,:,sc]*(1-scale)
            nominal=h.sum(2)
            real=nominal/cpi[:,None]
            unit=(nominal/units)/cpi[:,None]
            maxdd=np.maximum(maxdd,1-unit/peak_unit)
            underwater=np.where(unit>=peak_unit*(1-1e-12),0,np.maximum(underwater,1))
            maxunder=np.maximum(maxunder,underwater)
        newly=(np.isnan(years)) & (real[:,:,None]>=thresholds)
        years=np.where(newly,(t+1)/12,years)
        if (t+1)%120==0:
            j=(t+1)//120-1
            exposure[:,:,j,0]=(1.99*h[:,:,AI['SC2X']]+h[:,:,AI['EQ']]
                +.9*h[:,:,AI['NTSG']]+h[:,:,AI['TEGE']]+h[:,:,AI['MAN']]+h[:,:,AI['MAN_USD']]
                +sum(h[:,:,AI[x]] for x in FACTOR_INPUTS))/nominal
            exposure[:,:,j,1]=(h[:,:,AI['DBI']]+h[:,:,AI['BNP']]+h[:,:,AI['TEGE']]+h[:,:,AI['MAN']]+h[:,:,AI['MAN_USD']])/nominal
            exposure[:,:,j,2]=(.6*k*h[:,:,AI['NTSG']]+h[:,:,AI['DTEH']]+h[:,:,AI['EUR25']])/nominal
            exposure[:,:,j,3]=h[:,:,AI['SC2X']]/nominal
        if not np.isfinite(real).all() or (real<0).any():raise ValueError(f'invalid account month {t+1}')
    wealth=h.sum(2)/cpi[:,None]
    if terminal_only:return dict(wealth=wealth)
    irr=real_irr(wealth,flows)
    return dict(wealth=wealth,irr=irr,years=years,unit_maxdd=maxdd,
                underwater=maxunder,exposure=exposure,turnover=turnover,fees=fees,
                tw_cagr=np.power((h.sum(2)/units)/cpi[:,None],1/30)-1)
