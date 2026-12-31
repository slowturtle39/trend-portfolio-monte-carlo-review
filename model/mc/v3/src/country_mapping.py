"""§4 equal monthly log shifts and N-window audit under amendment v3-2."""
from pathlib import Path
import hashlib
import json
import sys
from time import perf_counter
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'mc/src'))
from gate_g2 import build_panel
OUT=ROOT/'mc/v3/results_r2'
COUNTRY=ROOT/'sources/data/jst-real-returns-2025.csv'


def primitives(panel):
    equity=(1+panel.BM_URTHSIM)*(1+panel.fx_local_per_usd)/(1+panel.inflation)-1
    cash=(1+panel.c_eur)/(1+panel.inflation)-1
    rawweights=np.array([.79,.11,.065,.03])
    bonds=panel[['BOND_USA_10Y','BOND_DEU_10Y','BOND_JPN_10Y','BOND_GBR_10Y']].to_numpy()
    bond=(np.nan_to_num(bonds)*rawweights).sum(axis=1)/(np.isfinite(bonds)*rawweights).sum(axis=1)
    return pd.DataFrame({'equity_real_log':np.log1p(equity),
                         'cash_real_log':np.log1p(cash),
                         'bond_excess_log':np.log1p(bond)},index=panel.index)


def map_year(base, year, country_row):
    if not 1972 <= year <= 2025:
        raise ValueError('v3-2 C/N country years are 1972–2025')
    months=pd.period_range(f'{year}-01',f'{year}-12',freq='M')
    missing=months.difference(base.index)
    if len(missing):raise ValueError('same-calendar panel months missing: '+','.join(map(str,missing)))
    q=base.loc[months].copy()
    targets={'equity_real_log':float(country_row.equity_real),
             'cash_real_log':float(country_row.short_real),
             'bond_excess_log':float(country_row.bond_real-country_row.short_real)}
    for column,annual in targets.items():
        if annual<=-1:raise ValueError('annual return <= -100%')
        q[column]+=(np.log1p(annual)-q[column].sum())/12
    return q,targets


def audit():
    started=perf_counter()
    p=build_panel()[0];base=primitives(p)
    country=pd.read_csv(COUNTRY).query('1972<=year<=2025')
    names=sorted(country.country.unique())
    missing=[];checks=[]
    for name in names:
        rows=country[country.country==name].set_index('year')
        for year in range(1972,2026):
            if year not in rows.index:
                if name=='Spain' and year==2018:
                    missing.append(dict(country=name,year=year,reason='v3-2: Spain block stops and redraws; no annual row'))
                else:
                    missing.append(dict(country=name,year=year,reason='annual country row missing'))
                continue
            try:q,target=map_year(base,year,rows.loc[year])
            except ValueError as error:
                missing.append(dict(country=name,year=year,reason=str(error)))
                continue
            for column,annual in target.items():
                rebuilt=float(np.expm1(q[column].sum()))
                checks.append(dict(country=name,year=year,primitive=column,target=annual,
                                   mapped=rebuilt,absolute_error=abs(rebuilt-annual)))
    windows=[]
    for name in names:
        q=country[country.country==name].set_index('year').reindex(range(1972,2026))
        values=[(float(np.expm1(np.log1p(q.loc[start:start+29,'equity_real']).mean())),start)
                for start in range(1972,1997)
                if q.loc[start:start+29,'equity_real'].notna().all()]
        if not values: raise ValueError(f'no complete 30-year window for {name}')
        value,start=min(values)
        windows.append(dict(history='country minimum',country=name,start_year=start,end_year=start+29,
                            equity_real_cagr=value,status='[arith] minimum of complete30-year windows; Spain2018 excluded under v3-2' if name=='Spain' else '[arith] minimum of complete30-year windows'))
    japan=country.query("country=='Japan' and 1990<=year<=2019")
    assert len(japan)==30
    windows.append(dict(history='Japan1990–2019',country='Japan',start_year=1990,end_year=2019,
                        equity_real_cagr=float(np.expm1(np.log1p(japan.equity_real).mean())),
                        status='[source] named window; [arith] annualised equity return'))
    d=pd.DataFrame(checks)
    maximum=float(d.absolute_error.max())
    assert maximum<1e-12
    # Validate the actual C sampler, including its year wrapping and Spain
    # redraw, rather than only validating the precomputed mapping formula.
    from engine_v3 import world_paths
    ix,delta,meta=world_paths('C',100,73107,p,120)
    mapped=base.to_numpy()[ix]+delta
    rows={(r.country,int(r.year)):r for r in country.itertuples(index=False)}
    path_error=0.
    for path in range(len(ix)):
        for step in range(30):
            name=meta['country_names'][meta['country'][path,step]]
            year=int(meta['year'][path,step])
            annual=rows[(name,year)]
            targets=(annual.equity_real,annual.short_real,annual.bond_real-annual.short_real)
            rebuilt=np.expm1(mapped[path,step*12:(step+1)*12].sum(0))
            path_error=max(path_error,float(np.max(np.abs(rebuilt-targets))))
    assert path_error<1e-12
    OUT.mkdir(parents=True,exist_ok=True)
    d.to_csv(OUT/'V7_AVAILABLE_ANNUAL_MAPPING.csv',index=False)
    pd.DataFrame(missing).to_csv(OUT/'V7_MISSING_COUNTRY_MONTHS.csv',index=False)
    pd.DataFrame(windows).to_csv(OUT/'N_WINDOW_AUDIT.csv',index=False)
    allowed_missing=all(x['country']=='Spain' and x['year']==2018 for x in missing)
    result=dict(gate='V7',status='PASS' if allowed_missing and path_error<1e-12 else 'FAIL',countries=len(names),
                expected_country_years=16*54,source_country_years=len(country),
                tested_country_years=len(d)//3,tested_identities=len(d),
                maximum_available_year_error=maximum,arithmetic_tolerance=1e-12,
                C_path_years_tested=3000,C_path_maximum_error=path_error,
                missing=missing,source=str(COUNTRY.relative_to(ROOT)),
                source_sha256=hashlib.sha256(COUNTRY.read_bytes()).hexdigest(),
                scope='v3-2 available-year primitive identities and 100 sampled C paths; Spain2018 block redraw and N-window exclusion',
                runtime_seconds=perf_counter()-started,
                annual_bond_definition='[arith] literal frozen bond_real minus short_real; annual compounded monthly excess matched to that difference')
    (OUT/'V7_STATUS.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='missing'}))


if __name__=='__main__':audit()
