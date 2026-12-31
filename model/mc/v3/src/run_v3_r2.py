"""Resumable v3 runner. Every cell is an atomic JSON file in results/cells.

Stages are ordered. The runner never opens portfolio tables before all
pass/fail gates have been recorded as passing in GATES.md.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
from pathlib import Path
import json
import os
import sys
import time
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
RESULTS=ROOT/'mc/v3/results_r2'
CELLS=RESULTS/'cells'
PROGRESS=RESULTS/'PROGRESS.log'
sys.path.insert(0,str(ROOT/'mc/src'))
from engine_v3 import panel_inputs,world_paths,make_products,account_paths,weight_matrix,ASSETS
from engine import indices_stationary
from model_core import grid,always_shown,legacy_grid
from report_v3 import summarize


def atomic_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    os.replace(tmp,path)


def log(message):
    PROGRESS.parent.mkdir(parents=True,exist_ok=True)
    with PROGRESS.open('a',encoding='utf-8') as f:
        f.write(datetime.now(timezone.utc).isoformat()+' '+message+'\n')


def cell_name(stage,world,w,variant='base',named=None):
    wstr=str(w).replace('.','p')
    extra='_'+named.replace(' ','_') if named else ''
    return f'S{stage}_{world}_w{wstr}_{variant}{extra}'


def run_cell(spec):
    """One worker owns one file; fixed batches preserve common paths per mix."""
    started=time.perf_counter()
    path=Path(spec.get('out_dir',CELLS))/(spec['name']+'.json')
    if path.exists():return dict(cell=spec['name'],status='SKIP',runtime_seconds=0)
    p=panel_inputs()
    names,weights=weight_matrix(spec['mixes'])
    count=int(spec['paths'])
    batch_size=int(spec.get('batch_size',64))
    blocks=spec.get('block',120 if spec['world']=='C' else 36)
    outputs=[]
    sum_r=np.zeros(len(ASSETS));sum_rr=np.zeros((len(ASSETS),len(ASSETS)));nr=0
    for batch,lo in enumerate(range(0,count,batch_size)):
        n=min(batch_size,count-lo)
        seed=spec['seed']+batch
        ix,delta,_=world_paths(spec['world'],n,seed,p,blocks,spec.get('named'),
                               start_year=(1990 if spec['world']=='C' else 1989)
                               if spec.get('ma_window') else 1972)
        r,inf,draws=make_products(p,ix,delta,spec['w'],seed+100_000,
            sd_scale=spec.get('sd_scale',1.),spread=spec.get('spread',0.),
            rho=spec.get('rho','base'),k=spec.get('k',1.),world=spec['world'],
            deterministic=spec.get('deterministic',False),
            trend_center=spec.get('trend_center'),
            comm_zero_excess=spec.get('comm_zero_excess',False))
        flat=r.reshape(-1,len(ASSETS))
        sum_r+=flat.sum(0);sum_rr+=flat.T@flat;nr+=len(flat)
        out=account_paths(r,inf,weights,names,trade_cost=spec.get('trade_cost',.0025),
                          rebalance=spec.get('rebalance','contributions'),
                          cpi_contrib=spec.get('cpi_contrib',False),k=spec.get('k',1.))
        outputs.append(out)
        if batch%max(1,round(500/batch_size))==0:
            log(f"{spec['name']} batch {batch+1}/{int(np.ceil(count/batch_size))}")
    mean=sum_r/nr
    cov=(sum_rr-nr*np.outer(mean,mean))/(nr-1)
    rows=summarize(outputs,names,weights,cov)
    comparisons=[]
    compare_pairs=dict(spec.get('compare_pairs',{}))
    if spec['stage'] in (3,4) and 'CUR-NOW' in names:
        compare_pairs.update({name:'CUR-NOW' for name in names
                              if name.startswith('CUR-') and name!='CUR-NOW'})
    if compare_pairs:
        all_wealth=np.concatenate([x['wealth'] for x in outputs])
        for variant,base in compare_pairs.items():
            difference=all_wealth[:,names.index(variant)]-all_wealth[:,names.index(base)]
            vr=next(x for x in rows if x['mix']==variant)
            br=next(x for x in rows if x['mix']==base)
            comparisons.append(dict(variant=variant,base=base,
                paired_change_P10_EUR=float(np.quantile(difference,.1)),
                paired_change_P50_EUR=float(np.median(difference)),
                paired_change_mean_EUR=float(difference.mean()),
                gives_up_P10_EUR=float(-np.quantile(difference,.1)),
                gives_up_P50_EUR=float(-np.median(difference)),
                change_wealth_P50_EUR=vr['wealth_P50_EUR']-br['wealth_P50_EUR'],
                change_wealth_P10_EUR=vr['wealth_P10_EUR']-br['wealth_P10_EUR'],
                change_unit_maxDD_P90=vr['unit_maxDD_P90']-br['unit_maxDD_P90'],
                change_unit_DD_over_50_share=vr['unit_DD_over_50_share']-br['unit_DD_over_50_share'],
                change_years_to_1m_P50=(vr['years_to_1m_P50']-br['years_to_1m_P50']
                    if vr['years_to_1m_P50'] is not None and br['years_to_1m_P50'] is not None else None)))
    result=dict(cell=spec['name'],stage=spec['stage'],world=spec['world'],w=spec['w'],
                variant=spec.get('variant','base'),paths=count,seed=spec['seed'],
                mixes=list(spec['mixes']),rows=rows,comparisons=comparisons,
                labels={'return_levels':'[source] anchors and panel; [choice] blend and draw SDs',
                        'trading_cost':'[choice] frozen §1',
                        'MC_band':'[arith] approximate 2-SE local quantile spacing',
                        'COMM':'[source] AQR equal-weight excess; [choice] v3-18 seven mean-filled months, EUR collateral and FX-converted USD excess; ICOM/CMOD index mismatch',
                        'COMM_zero_excess':spec.get('comm_zero_excess',False)},
                runtime_seconds=time.perf_counter()-started)
    atomic_json(path,result)
    return dict(cell=spec['name'],status='DONE',runtime_seconds=result['runtime_seconds'])


def dispatch(specs,workers):
    todo=[s for s in specs if not (CELLS/(s['name']+'.json')).exists()]
    if not todo:return
    log(f'dispatch {len(todo)} cells with {workers} workers')
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(run_cell,s):s['name'] for s in todo}
        for future in as_completed(futures):
            outcome=future.result()
            log(json.dumps(outcome))


def stage1(workers):
    mixes={**grid(),**always_shown()}
    specs=[]
    for world,w,variant,center in [('R',0.,'base',None),('R',.5,'base',None),
                                   ('R',1.,'base',None),('C',.5,'base',None),
                                   ('R',.5,'trend020',.20)]:
        name=cell_name(1,world,w,variant)
        specs.append(dict(name=name,stage=1,world=world,w=w,paths=5000,
                          seed=31001,mixes=mixes,batch_size=64,
                          variant=variant,trend_center=center))
    dispatch(specs,workers)
    runtimes=[json.loads((CELLS/(s['name']+'.json')).read_text())['runtime_seconds'] for s in specs]
    # The measured time is the basis for the only authorized path-count change.
    runtime=dict(stage1_cell_seconds=runtimes,stage1_total_worker_seconds=sum(runtimes),
                 stage1_wall_estimate_seconds=sum(runtimes)/max(1,workers),
                 stage1_completed_utc=datetime.now(timezone.utc).isoformat())
    atomic_json(RESULTS/'STAGE1_RUNTIME.json',runtime)
    log('Stage 1 complete; '+json.dumps(runtime))


def stage2():
    specs=[('R',0.,'base'),('R',.5,'base'),('R',1.,'base'),
           ('C',.5,'base'),('R',.5,'trend020')]
    tables={}
    for world,w,variant in specs:
        path=CELLS/(cell_name(1,world,w,variant)+'.json')
        if not path.exists():raise RuntimeError('Stage 1 incomplete: '+path.name)
        data=json.loads(path.read_text(encoding='utf-8'))
        tables[(world,w,variant)]={x['mix']:x for x in data['rows']}
    candidates=list(grid())
    floors={c:tables[c]['P0']['wealth_P10_EUR'] for c in specs}
    survivors=[m for m in candidates if all(tables[c][m]['wealth_P10_EUR']>=floors[c] for c in floors)]
    if len(survivors)>60:
        central=tables[('R',.5,'base')]
        top=sorted(survivors,key=lambda m:central[m]['wealth_P50_EUR'],reverse=True)[:60]
        shallow=sorted(survivors,key=lambda m:central[m]['unit_maxDD_P90'])[:10]
        top_median=max(central[m]['wealth_P50_EUR'] for m in survivors)
        band=[m for m in survivors if central[m]['wealth_P50_EUR']>=.95*top_median]
        band_shallow=sorted(band,key=lambda m:central[m]['unit_maxDD_P90'])[:30]
        shortlist=list(dict.fromkeys(top+shallow+band_shallow))
        rule='top 60 median, 10 shallowest floor survivors, 30 shallowest within 5% median band'
    elif len(survivors)<10:
        deficits={m:sum(max(0.,1-tables[c][m]['wealth_P10_EUR']/floors[c]) for c in floors) for m in candidates}
        shortlist=sorted(candidates,key=lambda m:(deficits[m],-tables[('R',.5,'base')][m]['wealth_P50_EUR']))[:10]
        rule='fewer than 10 survive; 10 lowest summed relative P10 floor deficits [choice tie metric]'
    else:
        shortlist=survivors
        rule='all floor survivors retained'
    result=dict(stage=2,status='COMPLETE',screen_cells=[cell_name(1,a,b,c) for a,b,c in specs],
                floor_p10_eur={cell_name(1,a,b,c):v for (a,b,c),v in floors.items()},
                survivor_count=len(survivors),survivors=survivors,
                median_band_count=len(band) if len(survivors)>60 else None,
                shortlist_count=len(shortlist),shortlist=shortlist,rule=rule)
    atomic_json(RESULTS/'STAGE2_SHORTLIST.json',result)
    log('Stage 2 complete; survivors '+str(len(survivors))+' shortlist '+str(len(shortlist)))
    return result


def _gate_record(name,status,evidence,rule):
    return dict(gate=name,status=status,evidence=evidence,rule=rule)


def cached_report(path,runner):
    if path.exists():
        result=json.loads(path.read_text(encoding='utf-8'))
        if result.get('status')=='REPORTED':return result
    return runner()


def write_gate_table(rows):
    lines=['# v3 second-run gates — frozen protocol §9 and amendment v3-6',
           '', '| Gate | Status | Evidence |', '|---|---|---|']
    for r in rows:
        lines.append(f"| {r['gate']} | {r['status']} | {r['evidence']} |")
    lines.extend(['','| Rule | Value |','|---|---|',
                  '| Portfolio tables | Open only if V1,V2,V3,V4,V6,V7,V9 pass. |',
                  '| V5, V8 | Report-only. |'])
    path=RESULTS/'GATES.md'
    tmp=path.with_name(path.name+f'.{os.getpid()}.tmp')
    tmp.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    os.replace(tmp,path)


def gates(workers):
    """Required gates stop the runner immediately on FAIL."""
    from gate_v1 import run as v1
    from gate_v2 import run as v2
    from gate_v3 import run as v3
    from gate_v4 import run as v4
    from country_mapping import audit as v7
    from gate_v6 import run as v6
    rows=[]
    required=[('V1',v1,'V1_STATUS.json'),('V2',v2,'V2_STATUS.json'),
              ('V3',v3,'V3_STATUS.json'),('V4',v4,'V4_STATUS.json')]
    for name,fn,file in required:
        log(name+' starting')
        fn()
        result=json.loads((RESULTS/file).read_text(encoding='utf-8'))
        rows.append(_gate_record(name,result['status'],file,'pass/fail'))
        write_gate_table(rows)
        log(name+' '+result['status'])
        if result['status']!='PASS':raise RuntimeError(name+' failed; stages stopped')
    log('V6 starting; five seeds of 100,000 paths')
    result=v6(workers)
    rows.append(_gate_record('V6',result['status'],
                             f"V6_STATUS.json; {len(result['flagged_pairs'])} flagged pairs",'flag only'))
    write_gate_table(rows)
    if result['status']!='PASS':raise RuntimeError('V6 failed; stages stopped')
    log('V7 starting')
    v7()
    result=json.loads((RESULTS/'V7_STATUS.json').read_text(encoding='utf-8'))
    rows.append(_gate_record('V7',result['status'],'V7_STATUS.json','pass/fail'))
    write_gate_table(rows)
    if result['status']!='PASS':raise RuntimeError('V7 failed; stages stopped')
    from gate_v9 import run as v9
    log('V9 starting; six first-run Stage 3 base cells')
    result=v9(workers)
    rows.append(_gate_record('V9',result['status'],'V9_STATUS.json','pass/fail'))
    write_gate_table(rows)
    if result['status']!='PASS':raise RuntimeError('V9 failed; stages stopped')
    from gate_v5 import run as v5
    log('V5 starting; 5,000 vendor-recomputed paths')
    try:
        result=cached_report(RESULTS/'V5_STATUS.json',lambda:v5(workers))
    except Exception as error:
        result=dict(gate='V5',status='STOPPED',error=repr(error),
                    rule='report-only item stopped; other cells continue')
        atomic_json(RESULTS/'V5_STATUS.json',result)
        issue=ROOT/'mc/SPEC_ISSUES.md'
        with issue.open('a',encoding='utf-8') as handle:
            handle.write(f'\n| V3 second-run V5 runtime stop | {str(error).replace("|","/")} | V5 only; Stage 1–4 continue. |\n')
    rows.append(_gate_record('V5',result['status'],'V5_STATUS.json','report-only'))
    write_gate_table(rows)
    from gate_v8 import run as v8
    log('V8 starting; historical CSCV and leave-outs')
    try:
        result=cached_report(RESULTS/'V8_STATUS.json',v8)
    except Exception as error:
        result=dict(gate='V8',status='STOPPED',error=repr(error),
                    rule='report-only item stopped; other cells continue')
        atomic_json(RESULTS/'V8_STATUS.json',result)
        issue=ROOT/'mc/SPEC_ISSUES.md'
        with issue.open('a',encoding='utf-8') as handle:
            handle.write(f'\n| V3 second-run V8 runtime stop | {str(error).replace("|","/")} | V8 only; Stage 1–4 continue. |\n')
    rows.append(_gate_record('V8',result['status'],'V8_STATUS.json','report-only'))
    write_gate_table(rows)
    log('All pass/fail gates passed')
    return rows


def gates_passed():
    path=RESULTS/'GATES.md'
    if not path.exists():return False
    data=path.read_text(encoding='utf-8')
    return all(f'| {g} | PASS |' in data for g in ('V1','V2','V3','V4','V6','V7','V9'))


def final_path_count(workers,mix_count):
    runtime=json.loads((RESULTS/'STAGE1_RUNTIME.json').read_text(encoding='utf-8'))
    # §6 Stage 3/4 cell sizes, derived from measured Stage 1 portfolio-path time.
    base=np.mean(runtime['stage1_cell_seconds'])
    stage3_base_cells=23
    stress_cells=15
    stage4_addon_cells=8
    stage4_addon_stress_cells=3
    stage4_behavior_cells=35
    stage4_selected_mixes=24
    stage4_addon_mixes_estimate=140
    stage4_tax_cells=54
    stage4_tax_behavior_cells=35
    # Paired stress/behaviour cells each run both baseline and changed accounts.
    portfolio_path_equivalents=(stage3_base_cells*mix_count+
        stress_cells*2*min(mix_count,28)+
        stage4_addon_cells*stage4_addon_mixes_estimate+
        stage4_addon_stress_cells*2*stage4_addon_mixes_estimate+
        stage4_behavior_cells*2*stage4_selected_mixes+
        stage4_tax_cells*stage4_selected_mixes*1.5+
        stage4_tax_behavior_cells*2*stage4_selected_mixes*1.5)*100000
    projected_worker_seconds=base*portfolio_path_equivalents/(5000*(8008+len(always_shown())))
    projected_wall_hours=projected_worker_seconds/max(1,workers)/3600
    paths=50000 if projected_wall_hours>48 else 100000
    estimate=dict(stage3_base_cells_estimate=stage3_base_cells,stress_cells_estimate=stress_cells,
                  stage4_addon_cells_estimate=stage4_addon_cells,
                  stage4_addon_stress_cells_estimate=stage4_addon_stress_cells,
                  stage4_behavior_cells_estimate=stage4_behavior_cells,
                  stage4_tax_cells_estimate=stage4_tax_cells,
                  stage4_tax_behavior_cells_estimate=stage4_tax_behavior_cells,
                  stopped_dtle_tax_cells_excluded=True,
                  projected_wall_hours=projected_wall_hours,workers=workers,
                  stage3_stage4_paths=paths,rule='§6 48-hour rule; only Stages 3/4 reduced if over 48 hours')
    atomic_json(RESULTS/'RUNTIME_ESTIMATE.json',estimate)
    log('Runtime estimate '+json.dumps(estimate))
    # [curated release] appends to private project logs removed
    return paths


def stage3(workers,paths):
    shortlist=json.loads((RESULTS/'STAGE2_SHORTLIST.json').read_text(encoding='utf-8'))['shortlist']
    grid_mixes=grid()
    mixes={m:grid_mixes[m] for m in shortlist}
    mixes.update(always_shown())
    specs=[]
    for world in ('R','C'):
        for w in (0.,.5,1.):
            specs.append(dict(name=cell_name(3,world,w),stage=3,world=world,w=w,
                              paths=paths,seed=43001,mixes=mixes,batch_size=128))
    sensitivity=[('block12',dict(block=12)),('block120',dict(block=120)),
                 ('sd0',dict(sd_scale=0.)),('sd150',dict(sd_scale=1.5)),
                 ('spread20',dict(spread=.002)),('rho80',dict(rho='rho80')),
                 ('k070',dict(k=.7)),('k130',dict(k=1.3)),
                 ('cost10',dict(trade_cost=.001)),('cost50',dict(trade_cost=.005)),
                 ('cpi_contrib',dict(cpi_contrib=True)),
                 ('annual',dict(rebalance='annual')),('band',dict(rebalance='band'))]
    for label,kwargs in sensitivity:
        specs.append(dict(name=cell_name(3,'R',.5,label),stage=3,world='R',w=.5,
                          variant=label,paths=paths,seed=43001,mixes=mixes,batch_size=128,**kwargs))
    for world in ('R','C'):
        for center,label in ((.20,'trend020'),(0.,'trend000')):
            specs.append(dict(name=cell_name(3,world,.5,label),stage=3,world=world,w=.5,
                              variant=label,paths=paths,seed=43001,mixes=mixes,batch_size=128,
                              trend_center=center))
    window=pd.read_csv(RESULTS/'N_WINDOW_AUDIT.csv')
    for row in window.itertuples(index=False):
        label=f'{row.country}_{row.start_year}_{row.end_year}'
        specs.append(dict(name=cell_name(3,'N',.5,label),stage=3,world='N',w=.5,
                          variant=label,paths=1,seed=43001,mixes=mixes,batch_size=1,
                          named=(row.country,int(row.start_year)),deterministic=True,sd_scale=0.))
    dispatch(specs,workers)
    atomic_json(RESULTS/'STAGE3_MANIFEST.json',dict(stage=3,cells=[s['name'] for s in specs],
                      paths=paths,mixes=list(mixes)))
    log('Stage 3 base/sensitivity/N complete; stress cells tracked separately')


def stage4_selection():
    shortlist=json.loads((RESULTS/'STAGE2_SHORTLIST.json').read_text(encoding='utf-8'))['shortlist']
    cells=[(a,b,'base') for a in ('R','C') for b in (0.,.5,1.)]
    cells.extend((a,.5,'trend020') for a in ('R','C'))
    tables={}
    for a,b,variant in cells:
        path=CELLS/(cell_name(3,a,b,variant)+'.json')
        if not path.exists():raise RuntimeError('Stage 3 base incomplete: '+path.name)
        x=json.loads(path.read_text(encoding='utf-8'))
        tables[(a,b,variant)]={r['mix']:r for r in x['rows']}
    survivors=[m for m in shortlist if all(tables[c][m]['wealth_P10_EUR']>=
                   tables[c]['P0']['wealth_P10_EUR'] for c in cells)]
    selected=sorted(survivors,key=lambda m:tables[('R',.5,'base')][m]['wealth_P50_EUR'],reverse=True)[:10]
    selected=list(dict.fromkeys(selected+list(always_shown())))
    result=dict(stage=4,shortlist_floor_survivors=survivors,
                ten_highest_median_floor_passing=selected[:min(10,len(survivors))],
                always_shown=list(always_shown()),selected=selected,
                rule='§6 and v3-11: final eight-cell floor, then R w0.5 median; always-shown appended')
    atomic_json(RESULTS/'STAGE4_SELECTION.json',result)
    return result


def addon_variants(selected):
    base={**grid(),**always_shown()}
    mixes={m:dict(base[m]) for m in selected}
    compare={}
    labels={}
    for name in selected:
        original=base[name]
        for product in ('DTEH','GOLD'):
            for source in ('TR','SC2X'):
                available=(original.get('TR',0.)+original.get('DBI',0.)+
                           original.get('BNP',0.)) if source=='TR' else original.get('SC2X',0.)
                key=f'{name}__{product}5_from_{source}'
                if available+1e-12<.05:
                    labels[key]='SKIPPED: source sleeve below 5%'
                    continue
                v=dict(original)
                if source=='TR' and 'TR' not in v:
                    for manager in ('DBI','BNP'):
                        if manager in v:v[manager]-=.05*original[manager]/available
                else:v[source]-=.05
                v[product]=v.get(product,0.)+.05
                mixes[key]=v;compare[key]=name
                labels[key]=('[choice] v3-13 5% slice; GOLD ETC, not UCITS' if
                             product=='GOLD' else '[choice] v3-13 5% long-bond slice')
        trend=original.get('TR',0.)+original.get('DBI',0.)+original.get('BNP',0.)
        if trend>0:
            if original.get('SC2X',0.)+1e-12>=trend/1.99:
                v=dict(original)
                for sleeve in ('TR','DBI','BNP'):v.pop(sleeve,None)
                v['TEGE']=v.get('TEGE',0.)+trend
                v['SC2X']-=trend/1.99
                v['EQ']=v.get('EQ',0.)+trend/1.99
                key=f'{name}__TEGE'
                mixes[key]=v;compare[key]=name
                labels[key]=f'[choice] v3-3 TEGE swap; minimum not met at start={80000*trend<50000}'
            else:
                labels[f'{name}__TEGE_SKIPPED']='v3-3 TEGE swap infeasible: SC2X would be negative'
        if original.get('MAN',0.)>0:
            v=dict(original);v['MAN_USD']=v.pop('MAN')
            key=f'{name}__MAN_USD'
            mixes[key]=v;compare[key]=name
            labels[key]='[source] I H USD share class; v3-9 sensitivity'
        if original.get('EQ',0.)>0:
            for factor in ('AVWS','XDEM','IWQU','IWVL','MIX4'):
                v=dict(original);amount=v.pop('EQ')
                if factor=='MIX4':
                    for f in ('AVWS','XDEM','IWQU','IWVL'):v[f]=v.get(f,0.)+amount/4
                else:v[factor]=v.get(factor,0.)+amount
                key=f'{name}__FACTOR_{factor}'
                mixes[key]=v;compare[key]=name;labels[key]='[choice] EQ factor replacement; frozen §5'
        if original.get('DTEH',0.)>0:
            v=dict(original);v['EUR25']=v.get('EUR25',0.)+v.pop('DTEH')
            key=f'{name}__EUR25'
            mixes[key]=v;compare[key]=name;labels[key]='[choice] EUR25 instead of DTEH; frozen §5'
        if original.get('MA',0.)==0:
            for percent in (5,10,20):
                fraction=percent/100
                v={sleeve:weight*(1-fraction) for sleeve,weight in original.items()}
                v['MA']=fraction
                key=f'{name}__MA{percent}'
                mixes[key]=v;compare[key]=name
                labels[key]=f'[choice] v3-16 merger arb {percent}% funded pro rata; own window only'
        for source,percentages in (('TR',(5,10,20)),('SC2X',(5,10))):
            available=(original.get('TR',0.)+original.get('DBI',0.)+
                       original.get('BNP',0.)) if source=='TR' else original.get('SC2X',0.)
            for percent in percentages:
                fraction=percent/100
                key=f'{name}__COMM{percent}_from_{source}'
                if available+1e-12<fraction:
                    labels[key]=f'SKIPPED: {source} source sleeve below {percent}%'
                    continue
                v=dict(original)
                if source=='TR' and 'TR' not in v:
                    for manager in ('DBI','BNP'):
                        if manager in v:v[manager]-=fraction*original[manager]/available
                else:v[source]-=fraction
                v['COMM']=v.get('COMM',0.)+fraction
                mixes[key]=v;compare[key]=name
                labels[key]=f'[choice] v3-16 COMM {percent}% from {source}; AQR equal-weight proxy, ICOM/CMOD index mismatch; v3-18 filled months'
    return mixes,compare,labels


def stage4_addons(workers,paths):
    selected=stage4_selection()['selected']
    mixes,compare,labels=addon_variants(selected)
    specs=[]
    for world,w in [('R',0.),('R',.5),('R',1.),('C',.5)]:
        allowed={m:v for m,v in mixes.items() if '__MA' not in m and '__COMM' not in m and
                 (('__MAN_USD' not in m) or w==.5)}
        pairs={m:b for m,b in compare.items() if m in allowed}
        specs.append(dict(name=cell_name(4,world,w,'addons'),stage=4,world=world,w=w,
                          variant='addons',paths=paths,seed=54001,mixes=allowed,
                          batch_size=128,compare_pairs=pairs))
        ma_keys={m for m in mixes if any(m.endswith(f'__MA{x}') for x in (5,10,20))}
        ma_mixes={m:v for m,v in mixes.items() if m in ma_keys or m in selected}
        ma_pairs={m:compare[m] for m in ma_keys}
        specs.append(dict(name=cell_name(4,world,w,'ma_own_window'),stage=4,world=world,w=w,
                          variant='ma_own_window',paths=paths,seed=54001,mixes=ma_mixes,
                          batch_size=128,compare_pairs=ma_pairs,ma_window=True))
        comm_pairs={m:b for m,b in compare.items() if '__COMM' in m}
        comm_mixes={m:v for m,v in mixes.items() if m in selected or m in comm_pairs}
        specs.append(dict(name=cell_name(4,world,w,'comm'),stage=4,world=world,w=w,
                          variant='comm',paths=paths,seed=54001,mixes=comm_mixes,
                          batch_size=128,compare_pairs=comm_pairs))
        if world=='R' and w==.5:
            specs.append(dict(name=cell_name(4,world,w,'comm_zero_excess'),stage=4,world=world,w=w,
                              variant='comm_zero_excess',paths=paths,seed=54001,
                              mixes=comm_mixes,batch_size=128,compare_pairs=comm_pairs,
                              comm_zero_excess=True))
    dispatch(specs,workers)
    atomic_json(RESULTS/'STAGE4_ADDON_MANIFEST.json',dict(stage=4,
        selected=selected,variants=labels,cells=[s['name'] for s in specs],
        comm_source='AQR equal-weight excess, v3-18 filled 2025-06..12'))
    log('Stage 4 TEGE/MA/COMM/factor/EUR25/MAN-USD add-ons complete')


STRESS_WINDOWS={
    'S-V':('2020-02','2020-06'),
    'S-NR':('2020-02','2020-06'),
    'S-REC':('2007-10','2009-02'),
    'S-INF2022':('2022-01','2022-10'),
    'S-INF1973':('1973-01','1974-09'),
    'S-WHIP':('2015-08','2016-02'),
    'S-HYB':('2020-02','2020-06'),
    'S-HYBx1.5':('2020-02','2020-06'),
}


def run_stress_cell(spec):
    path=Path(spec.get('out_dir',CELLS))/(spec['name']+'.json')
    if path.exists():return dict(cell=spec['name'],status='SKIP',runtime_seconds=0)
    start=time.perf_counter()
    p=panel_inputs()
    names,weights=weight_matrix(spec['mixes'])
    first,last=STRESS_WINDOWS[spec['event']]
    event_ix=p.index.get_indexer(pd.period_range(first,last,freq='M'))
    if (event_ix<0).any():raise ValueError('stress source month missing')
    start_month=int(spec['month'])-1
    if start_month+len(event_ix)>360:raise ValueError('stress overflows path')
    accumulated={name:[] for name in names}
    accumulated_dd={name:[] for name in names}
    dd_before={name:[] for name in names};dd_after={name:[] for name in names}
    years_before={name:[] for name in names};years_after={name:[] for name in names}
    for batch,lo in enumerate(range(0,spec['paths'],128)):
        n=min(128,spec['paths']-lo)
        seed=spec['seed']+batch
        ix,delta,_=world_paths('R',n,seed,p,start_year=1989 if spec.get('ma_window') else 1972)
        base,base_inf,_=make_products(p,ix,delta,.5,seed+100000)
        event_path=ix.copy()
        event_path[:,start_month:start_month+len(event_ix)]=event_ix[None,:]
        event,event_inf,_=make_products(p,event_path,delta,.5,seed+100000)
        if spec['event'].startswith('S-HYB'):
            from hybrid_v3 import apply_hybrid
            rate_ix=p.index.get_indexer(pd.period_range('2022-08','2022-09',freq='M'))
            rate_path=event_path.copy()
            rate_path[:,start_month:start_month+2]=rate_ix[None,:]
            rate,rate_inf,_=make_products(p,rate_path,delta,.5,seed+100000)
            event[:,start_month:start_month+2]=apply_hybrid(
                p,event[:,start_month:start_month+2],rate[:,start_month:start_month+2],
                event_ix[:2],rate_ix,spec.get('gold_multiplier',1.),
                1.5 if spec['event']=='S-HYBx1.5' else 1.)
            event_inf[:,start_month:start_month+2]=rate_inf[:,start_month:start_month+2]
        if spec['event']=='S-NR' or spec['event'].startswith('S-HYB'):
            from engine_v3 import AI
            cash=p.c_eur.to_numpy()[event_ix[2:]]
            event[:,start_month+2:start_month+5,:]=cash[None,:,None]
            event[:,start_month+2:start_month+5,AI['EQ']]=-.0014/12
            event[:,start_month+2:start_month+5,AI['SC2X']]=-(1.99-1)*cash[None,:]-.0045/12
            event[:,start_month+2:start_month+5,AI['NTSG']]=.1*cash[None,:]-.0025/12
            event[:,start_month+2:start_month+5,AI['DTEH']]=cash[None,:]-.001/12
            event[:,start_month+2:start_month+5,AI['EUR25']]=cash[None,:]-.0007/12
            event[:,start_month+2:start_month+5,AI['GOLD']]=cash[None,:]-.0012/12
            event[:,start_month+2:start_month+5,AI['COMM']]=cash[None,:]-.0019/12
            for name in ('TEGE','MAN','MAN_USD'):
                event[:,start_month+2:start_month+5,AI[name]]=cash[None,:]-(.0169-.008)/12
            from engine import FACTOR_INPUTS
            for name in FACTOR_INPUTS:
                event[:,start_month+2:start_month+5,AI[name]]=-FACTOR_INPUTS[name][3]/12
        before=account_paths(base,base_inf,weights,names)
        after=account_paths(event,event_inf,weights,names)
        for i,name in enumerate(names):
            accumulated[name].append(after['wealth'][:,i]-before['wealth'][:,i])
            accumulated_dd[name].append(after['unit_maxdd'][:,i]-before['unit_maxdd'][:,i])
            dd_before[name].append(before['unit_maxdd'][:,i]);dd_after[name].append(after['unit_maxdd'][:,i])
            years_before[name].append(before['years'][:,i,0]);years_after[name].append(after['years'][:,i,0])
        if batch%4==0:log(f"{spec['name']} batch {batch+1}/{int(np.ceil(spec['paths']/128))}")
    rows=[]
    for name in names:
        d=np.concatenate(accumulated[name]);dd=np.concatenate(accumulated_dd[name])
        bdd=np.concatenate(dd_before[name]);add=np.concatenate(dd_after[name])
        by=np.concatenate(years_before[name]);ay=np.concatenate(years_after[name])
        bfinite=by[np.isfinite(by)];afinite=ay[np.isfinite(ay)]
        rows.append(dict(mix=name,paired_wealth_change_P10_EUR=float(np.quantile(d,.1)),
                         paired_wealth_change_P50_EUR=float(np.median(d)),
                         paired_wealth_change_P90_EUR=float(np.quantile(d,.9)),
                         paired_wealth_change_mean_EUR=float(d.mean()),
                         paired_unit_maxDD_change_P50=float(np.median(dd)),
                         unit_maxDD_P90_stat_change=float(np.quantile(add,.9)-np.quantile(bdd,.9)),
                         unit_DD_over_50_share_stat_change=float((add>.5).mean()-(bdd>.5).mean()),
                         years_to_1m_P50_stat_change=(float(np.median(afinite)-np.median(bfinite))
                            if len(afinite) and len(bfinite) else None),
                         years_to_1m_not_reached_share_stat_change=float((~np.isfinite(ay)).mean()-(~np.isfinite(by)).mean())))
    comparisons=[]
    compare_pairs=dict(spec.get('compare_pairs',{}))
    if 'CUR-NOW' in names:
        compare_pairs.update({name:'CUR-NOW' for name in names
                              if name.startswith('CUR-') and name!='CUR-NOW'})
    for variant,base in compare_pairs.items():
        variant_change=np.concatenate(accumulated[variant])
        base_change=np.concatenate(accumulated[base])
        difference=variant_change-base_change
        comparisons.append(dict(variant=variant,base=base,
            stress_increment_P10_EUR=float(np.quantile(difference,.1)),
            stress_increment_P50_EUR=float(np.median(difference)),
            stress_increment_mean_EUR=float(difference.mean())))
    result=dict(cell=spec['name'],stage=spec['stage'],world='S',event=spec['event'],
                event_source_months=[first,last],inserted_at_month=spec['month'],
                gold_multiplier=spec.get('gold_multiplier',1.),
                beyond_history=spec['event']=='S-HYBx1.5',
                hybrid_sources=({'equity_commodity_gold_MA_COMM':'2020-02..2020-03',
                                 'rates_FX_cash_CPI':'2022-08..2022-09',
                                 'flat_months':'2020-04..2020-06',
                                 'vendor_start_states':'2020-01 equity/commodity; 2021-12 bond/FX'}
                                if spec['event'].startswith('S-HYB') else None),
                paths=spec['paths'],seed=spec['seed'],rows=rows,
                comparisons=comparisons,
                label=('[choice] v3-17 hybrid selective stress; beyond history equity ×1.5; gold multiplier applies cumulatively over two shock months; paired changes only, no probability or rank'
                       if spec['event']=='S-HYBx1.5' else
                       '[choice] v3-17 hybrid selective stress; gold multiplier applies cumulatively over two shock months; paired changes only, no probability or rank'
                       if spec['event']=='S-HYB' else
                       '[choice] selective stress event; paired changes only, no probability or rank'),
                trend_mean='full-panel era-neutral mean fixed before event slicing',
                runtime_seconds=time.perf_counter()-start)
    atomic_json(path,result)
    return dict(cell=spec['name'],status='DONE',runtime_seconds=result['runtime_seconds'])


def stage3_stress(workers,paths):
    shortlist=json.loads((RESULTS/'STAGE2_SHORTLIST.json').read_text(encoding='utf-8'))['shortlist']
    screen=json.loads((CELLS/(cell_name(1,'R',.5)+'.json')).read_text(encoding='utf-8'))
    screen_rows={x['mix']:x for x in screen['rows']}
    top=sorted(shortlist,key=lambda m:screen_rows[m]['wealth_P50_EUR'],reverse=True)[:20]
    source={**grid(),**always_shown()}
    mixes={m:source[m] for m in top}
    mixes.update(always_shown())
    specs=[]
    for event in STRESS_WINDOWS:
        for month in (61,121,241):
            specs.append(dict(name=f'S3_{event}_m{month}',stage=3,event=event,
                              month=month,paths=paths,seed=63001,mixes=mixes))
            if event.startswith('S-HYB'):
                for label,multiplier in (('gold_up10',1.1),('gold_down10',.9)):
                    specs.append(dict(name=f'S3_{event}_{label}_m{month}',stage=3,event=event,
                                      month=month,paths=paths,seed=63001,mixes=mixes,
                                      gold_multiplier=multiplier))
    todo=[s for s in specs if not (CELLS/(s['name']+'.json')).exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(run_stress_cell,s):s['name'] for s in todo}
        for f in as_completed(futures):log(json.dumps(f.result()))
    atomic_json(RESULTS/'STAGE3_STRESS_MANIFEST.json',dict(cells=[s['name'] for s in specs],
        hybrid_rule='v3-17 2020 equity/commodity/gold/COMM + 2022 rate/FX/cash/CPI; separate vendor starting states',
        comm_fill='v3-18 2025-06..12 mean excess; S-HYB COMM months observed 2020-02..03'))
    stress_live_table()
    log('Stage 3 direct-history stress events complete')


def stage4_addon_stress(workers,paths):
    selected=stage4_selection()['selected']
    variants,compare,_=addon_variants(selected)
    pairs={m:b for m,b in compare.items() if '__DTEH5_' in m or '__GOLD5_' in m}
    mixes={m:v for m,v in variants.items() if m in selected or m in pairs}
    specs=[]
    for event in ('S-V','S-REC','S-INF2022'):
        specs.append(dict(name=f'S4_{event}_m121_addon5',stage=4,event=event,
                          month=121,paths=paths,seed=64001,mixes=mixes,
                          compare_pairs=pairs))
    todo=[s for s in specs if not (CELLS/(s['name']+'.json')).exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(run_stress_cell,s):s['name'] for s in todo}
        for future in as_completed(futures):log(json.dumps(future.result()))
    atomic_json(RESULTS/'STAGE4_ADDON_STRESS_MANIFEST.json',
                dict(cells=[s['name'] for s in specs],variants=list(pairs),
                     label='[choice] v3-13 5% slices, paired stress increment'))


def stage4_ma_stress(workers,paths):
    selected=stage4_selection()['selected']
    variants,compare,_=addon_variants(selected)
    pairs={m:b for m,b in compare.items() if any(m.endswith(f'__MA{x}') for x in (5,10,20))}
    mixes={m:v for m,v in variants.items() if m in selected or m in pairs}
    specs=[]
    for event in ('S-V','S-REC','S-INF2022'):
        specs.append(dict(name=f'S4_{event}_m121_MA',stage=4,event=event,
                          month=121,paths=paths,seed=64001,mixes=mixes,
                          compare_pairs=pairs,ma_window=True))
    todo=[s for s in specs if not (CELLS/(s['name']+'.json')).exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(run_stress_cell,s):s['name'] for s in todo}
        for future in as_completed(futures):log(json.dumps(future.result()))
    atomic_json(RESULTS/'STAGE4_MA_STRESS_MANIFEST.json',
                dict(cells=[s['name'] for s in specs],variants=list(pairs),
                     label='[choice] v3-16 MA 5/10/20%, own 1989–2025 window'))


def stage4_comm_stress(workers,paths):
    selected=stage4_selection()['selected']
    variants,compare,_=addon_variants(selected)
    pairs={m:b for m,b in compare.items() if '__COMM' in m}
    mixes={m:v for m,v in variants.items() if m in selected or m in pairs}
    specs=[]
    for event in ('S-V','S-REC','S-INF1973','S-INF2022'):
        specs.append(dict(name=f'S4_{event}_m121_COMM',stage=4,event=event,
                          month=121,paths=paths,seed=64001,mixes=mixes,
                          compare_pairs=pairs))
    todo=[s for s in specs if not (CELLS/(s['name']+'.json')).exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(run_stress_cell,s):s['name'] for s in todo}
        for future in as_completed(futures):log(json.dumps(future.result()))
    atomic_json(RESULTS/'STAGE4_COMM_STRESS_MANIFEST.json',
                dict(cells=[s['name'] for s in specs],variants=list(pairs),
                     label='[choice] v3-16 COMM 5/10/20% from TR and 5/10% from SC2X; v3-18 seven mean-filled months'))


def stress_live_table():
    """Matched-date trend proxy and available observed manager rows."""
    from model_core import era_neutral_trend,COEFFICIENT_SQUARES
    p=panel_inputs()
    z=era_neutral_trend(p,.395)
    a=np.sqrt(COEFFICIENT_SQUARES['base'][0])
    modeled=a*z+(1-a)*z.mean()+p.c_usd
    live=pd.read_csv(ROOT/'mc/data/measurement_2026_11/MANAGER_NET_RETURNS_USD.csv')
    live.index=pd.PeriodIndex(live['month'],freq='M')
    rows=[]
    for label,first,last in [('2020 Feb–Mar','2020-02','2020-03'),
                             ('2022 event','2022-01','2022-10'),
                             ('2022 calendar','2022-01','2022-12')]:
        months=pd.period_range(first,last,freq='M')
        rows.append(dict(window=label,series='v3 common z, excess USD',
                         cumulative_return=float(np.prod(1+z.loc[months])-1),
                         months=len(months),basis='[choice] era-neutral panel proxy'))
        rows.append(dict(window=label,series='v3 DBi expected net USD',
                         cumulative_return=float(np.prod(1+modeled.loc[months])-1),
                         months=len(months),basis='[arith] manager mean, no random noise'))
        for name in ('DBMF_US','DBi_UCITS_EUR_to_USD','AQMIX','KMLM','CTA','Winton_USDI'):
            values=live[name].reindex(months)
            if values.notna().all():
                rows.append(dict(window=label,series=name,
                    cumulative_return=float(np.prod(1+values)-1),months=len(months),
                    basis='[source] matched monthly observed net USD return'))
    pd.DataFrame(rows).to_csv(RESULTS/'STRESS_TREND_LIVE.csv',index=False)


def timing_signals(p,ix,returns,rule):
    eq=returns[:,:,ASSETS.index('EQ')]+.0014/12
    index=np.cumprod(1+eq,axis=1)
    prior=np.pad(np.cumsum(index,axis=1),((0,0),(1,0)))
    avg=(prior[:,10:]-prior[:,:-10])/10
    below=np.zeros(ix.shape,dtype=bool)
    below[:,9:]=index[:,9:]<avg
    if rule==1:return below
    u=pd.read_csv(ROOT/'mc/v3/data/UNRATE.csv')
    u.index=pd.PeriodIndex(u.iloc[:,0].str[:7],freq='M')
    unemployment=pd.to_numeric(u['UNRATE'],errors='coerce').reindex(p.index).ffill().to_numpy()[ix]  # v3-4: Oct 2025 not published; carry Sep 2025 forward
    if not np.isfinite(unemployment).all():raise ValueError('UNRATE path missing')
    above=np.zeros(ix.shape,dtype=bool)
    for t in range(12,ix.shape[1]):
        above[:,t]=unemployment[:,t-1]>unemployment[:,t-12:t].mean(1)
    return below & above


def run_behavior_cell(spec):
    path=CELLS/(spec['name']+'.json')
    if path.exists():return dict(cell=spec['name'],status='SKIP',runtime_seconds=0)
    started=time.perf_counter()
    p=panel_inputs()
    names,weights=weight_matrix(spec['mixes'])
    outputs=[];changes=[];dd_changes=[];before_dd=[];scales=[]
    sum_r=np.zeros(len(ASSETS));sum_rr=np.zeros((len(ASSETS),len(ASSETS)));nr=0
    batch_size=128
    for batch,lo in enumerate(range(0,spec['paths'],batch_size)):
        n=min(batch_size,spec['paths']-lo);seed=spec['seed']+batch
        if spec.get('era'):
            mask=(p.index<pd.Period('1998-01','M')) if spec['era']=='early' else (p.index>=pd.Period('1998-01','M'))
            pool=np.flatnonzero(mask)
            ix=pool[indices_stationary(n,360,len(pool),36,seed)]
            delta=np.zeros((n,360,3),dtype=np.float32)
        else:
            ix,delta,_=world_paths(spec['world'],n,seed,p,120 if spec['world']=='C' else 36)
        r,inf,_=make_products(p,ix,delta,spec['w'],seed+100000,world=spec['world'])
        flat=r.reshape(-1,len(ASSETS));sum_r+=flat.sum(0);sum_rr+=flat.T@flat;nr+=len(flat)
        before=account_paths(r,inf,weights,names)
        if spec['behavior'].startswith('abandon'):
            threshold=float(spec['behavior'].removeprefix('abandon'))/100
            after=account_paths(r,inf,weights,names,abandon=threshold)
        elif spec['behavior']=='timing3':
            rv=p.daily_log_variance.to_numpy()[ix]
            median_rv=float(np.median(p.daily_log_variance))
            scale=np.minimum(1.,np.divide(median_rv,rv,out=np.ones_like(rv),where=rv>0))
            scales.append(scale)
            after=account_paths(r,inf,weights,names,vol_scale=scale)
        else:
            rule=int(spec['behavior'].removeprefix('timing'))
            after=account_paths(r,inf,weights,names,timing_signal=timing_signals(p,ix,r,rule))
        outputs.append(after)
        changes.append(after['wealth']-before['wealth'])
        dd_changes.append(after['unit_maxdd']-before['unit_maxdd'])
        before_dd.append(before['unit_maxdd'])
        if batch%4==0:log(f"{spec['name']} batch {batch+1}/{int(np.ceil(spec['paths']/batch_size))}")
    mean=sum_r/nr;cov=(sum_rr-nr*np.outer(mean,mean))/(nr-1)
    rows=summarize(outputs,names,weights,cov)
    delta=np.concatenate(changes);dd=np.concatenate(dd_changes)
    baseline_dd=np.concatenate(before_dd)
    after_dd=np.concatenate([x['unit_maxdd'] for x in outputs])
    paired=[dict(mix=name,wealth_change_P10_EUR=float(np.quantile(delta[:,i],.1)),
                 wealth_change_P50_EUR=float(np.median(delta[:,i])),
                 wealth_change_mean_EUR=float(delta[:,i].mean()),
                 unit_maxDD_change_P50=float(np.median(dd[:,i])),
                 unit_maxDD_P90_stat_change=float(np.quantile(after_dd[:,i],.9)-np.quantile(baseline_dd[:,i],.9)),
                 unit_DD_over_50_share_stat_change=float((after_dd[:,i]>.5).mean()-(baseline_dd[:,i]>.5).mean()))
            for i,name in enumerate(names)]
    result=dict(cell=spec['name'],stage=4,world=spec['world'],w=spec['w'],
                era=spec.get('era'),behavior=spec['behavior'],paths=spec['paths'],
                rows=rows,paired_changes=paired,
                label='[choice] frozen §6 behavior; comparison uses identical path, draws and costs',
                unrate_label='revised FRED UNRATE with one-month publication lag; not vintage' if spec['behavior']=='timing2' else None,
                scale_share_months_below_1=float(np.mean(np.concatenate(scales)<1)) if scales else None,
                scale_mean=float(np.mean(np.concatenate(scales))) if scales else None,
                runtime_seconds=time.perf_counter()-started)
    atomic_json(path,result)
    return dict(cell=spec['name'],status='DONE',runtime_seconds=result['runtime_seconds'])


def stage4_behaviors(workers,paths):
    selected=stage4_selection()['selected']
    source={**grid(),**always_shown()}
    mixes={m:source[m] for m in selected}
    specs=[]
    for world,w in [('R',0.),('R',.5),('R',1.),('C',.5)]:
        for behavior in ('abandon50','abandon60','timing1','timing2','timing3'):
            if world=='C' and behavior.startswith('timing'):continue
            specs.append(dict(name=cell_name(4,world,w,behavior),stage=4,world=world,w=w,
                              behavior=behavior,paths=paths,seed=74001,mixes=mixes))
    for era in ('early','late'):
        for w in (0.,.5,1.):
            for behavior in ('timing1','timing2','timing3'):
                specs.append(dict(name=cell_name(4,'R',w,behavior+'_'+era),
                                  stage=4,world='R',w=w,behavior=behavior,
                                  era=era,paths=paths,seed=74001,mixes=mixes))
    todo=[s for s in specs if not (CELLS/(s['name']+'.json')).exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(run_behavior_cell,s):s['name'] for s in todo}
        for f in as_completed(futures):log(json.dumps(f.result()))
    atomic_json(RESULTS/'STAGE4_BEHAVIOR_MANIFEST.json',dict(cells=[s['name'] for s in specs],
        stopped_items={'tax_abandonment':'SPEC_ISSUES.md V3-12',
                       'tax_timing':'SPEC_ISSUES.md V3-12'}))
    log('Stage 4 pre-tax abandonment and timing complete')


def render_tables():
    """Tabular outputs only. No mix ranking or interpretation is written."""
    frames=[];addon=[];addon_stress=[];stress=[];behavior=[];cur_paired=[]
    table_dir=RESULTS/'tables'
    table_dir.mkdir(exist_ok=True)
    grid_mixes=grid()
    shown_mixes=always_shown()
    manifest=RESULTS/'STAGE4_ADDON_MANIFEST.json'
    addon_labels=json.loads(manifest.read_text(encoding='utf-8')).get('variants',{}) if manifest.exists() else {}
    for path in sorted(CELLS.glob('*.json')):
        cell=json.loads(path.read_text(encoding='utf-8'))
        if 'rows' in cell and cell.get('world')!='S':
            local_rows=[]
            for row in cell['rows']:
                flat={k:(json.dumps(v,sort_keys=True) if isinstance(v,dict) else v) for k,v in row.items()}
                weights=grid_mixes.get(row['mix'],shown_mixes.get(row['mix'],{}))
                man_weight=weights.get('MAN',0.)
                flat['MAN_TEGE_proxy_label']=('[reasoning] same expected net return and structure where TEGE minimum permits; currency and idiosyncratic noise differ'
                                               if man_weight else None)
                flat['TEGE_50k_minimum_met_at_start_for_MAN_weight']=(80000*man_weight>=50000) if man_weight else None
                flat['MAN_access_label']=None  # [curated release] broker-specific access label removed
                flat['GOLD_product_label']='ETC, not UCITS' if weights.get('GOLD',0.) else None
                flat['COMM_source_label']=('[source] AQR equal-weight USD excess proxy; [choice] seven 2025 months filled with observed-series mean; ICOM/CMOD Bloomberg index mismatch'
                                           if '__COMM' in row['mix'] else None)
                local_rows.append(flat)
                frames.append(dict(cell=cell['cell'],stage=cell['stage'],world=cell['world'],
                                   w=cell['w'],variant=cell.get('variant'),**flat))
            pd.DataFrame(local_rows).to_csv(table_dir/(cell['cell']+'.csv'),index=False)
        for comp in cell.get('comparisons',[]):
            if comp['variant'].startswith('CUR-') and comp['base']=='CUR-NOW':
                cur_paired.append(dict(cell=cell['cell'],stage=cell['stage'],world=cell['world'],
                                       w=cell.get('w'),event=cell.get('event'),**comp))
            if cell.get('world')=='S':
                addon_stress.append(dict(cell=cell['cell'],event=cell['event'],
                                         inserted_at_month=cell['inserted_at_month'],
                                         COMM_fill_label='filled 2025-06..12' if '__COMM' in comp['variant'] else None,
                                         **comp))
            else:
                addon.append(dict(cell=cell['cell'],world=cell['world'],w=cell['w'],
                                  label=addon_labels.get(comp['variant']),**comp))
        if cell.get('world')=='S':
            for row in cell.get('rows',[]):stress.append(dict(cell=cell['cell'],event=cell['event'],
                inserted_at_month=cell['inserted_at_month'],
                COMM_fill_label='filled 2025-06..12' if '__COMM' in row['mix'] else None,**row))
        for row in cell.get('paired_changes',[]):
            behavior.append(dict(cell=cell['cell'],world=cell['world'],w=cell['w'],
                                 behavior=cell['behavior'],era=cell.get('era'),**row))
    if frames:
        all_cells=pd.DataFrame(frames)
        all_cells.to_csv(RESULTS/'ALL_CELLS.csv',index=False)
        all_cells.to_html(RESULTS/'ALL_CELLS.html',index=False,escape=True,
                          classes='v3-table',border=0)
    if addon:pd.DataFrame(addon).to_csv(RESULTS/'ADDON_GIVES_UP.csv',index=False)
    if cur_paired:pd.DataFrame(cur_paired).to_csv(RESULTS/'CUR_PAIRED.csv',index=False)
    if addon_stress:pd.DataFrame(addon_stress).to_csv(RESULTS/'ADDON_STRESS.csv',index=False)
    if stress:pd.DataFrame(stress).to_csv(RESULTS/'STRESS_DELTAS.csv',index=False)
    if behavior:pd.DataFrame(behavior).to_csv(RESULTS/'BEHAVIOR_PAIRED_CHANGES.csv',index=False)
    base={}
    for world in ('R','C'):
        for w in (0.,.5,1.):
            path=CELLS/(cell_name(3,world,w)+'.json')
            if not path.exists():continue
            data=json.loads(path.read_text(encoding='utf-8'))
            base[(world,w,'base')]={x['mix']:x for x in data['rows']}
    if len(base)==6:
        for world in ('R','C'):
            for variant in ('trend020','trend000'):
                path=CELLS/(cell_name(3,world,.5,variant)+'.json')
                if path.exists():
                    data=json.loads(path.read_text(encoding='utf-8'))
                    base[(world,.5,variant)]={x['mix']:x for x in data['rows']}
        mixes=list(next(iter(base.values())))
        map_rows=[];sensitivity=[];flips=[]
        floor_cells=[c for c in base if c[2]=='base' or c[2]=='trend020']
        for m in mixes:
            row=dict(mix=m)
            for (world,w,variant),table in base.items():
                label=f'{world}_w{w}_{variant}'
                ratio=table[m]['wealth_P10_EUR']/table['P0']['wealth_P10_EUR']
                row[label+'_P10_over_P0']=ratio
                row[label+'_passes_floor']=ratio>=1
                if variant=='trend000':
                    row[label+'_information_only']=True
            row['passes_all_eight']=all(base[c][m]['wealth_P10_EUR']>=
                base[c]['P0']['wealth_P10_EUR'] for c in floor_cells)
            map_rows.append(row)
            for bump in (0.,.1,.2):
                sensitivity.append(dict(mix=m,p0_p10_bump=bump,
                    survives_all_eight=all(base[c][m]['wealth_P10_EUR']>=
                        (1+bump)*base[c]['P0']['wealth_P10_EUR'] for c in floor_cells)))
            central=base[('R',.5,'base')][m]
            for (world,w,variant),table in base.items():
                if (world,w,variant)==('R',.5,'base'):continue
                flips.append(dict(mix=m,assumption=f'{world} w={w} {variant}',
                    floor_cell=(world,w,variant) in floor_cells,
                    floor_ratio=table[m]['wealth_P10_EUR']/table['P0']['wealth_P10_EUR'],
                    median_change_EUR=table[m]['wealth_P50_EUR']-central['wealth_P50_EUR'],
                    passes_floor=table[m]['wealth_P10_EUR']>=table['P0']['wealth_P10_EUR']))
        pd.DataFrame(map_rows).to_csv(RESULTS/'REGION_MAP.csv',index=False)
        pd.DataFrame(sensitivity).to_csv(RESULTS/'FLOOR_SENSITIVITY.csv',index=False)
        pd.DataFrame(flips).to_csv(RESULTS/'ASSUMPTION_FLIPS.csv',index=False)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['gates','1','2','3','4','all'],required=True)
    parser.add_argument('--workers',type=int,default=1)
    args=parser.parse_args()
    if not 1<=args.workers<=12:parser.error('--workers must be 1..12')
    RESULTS.mkdir(parents=True,exist_ok=True);CELLS.mkdir(exist_ok=True)
    log(f"runner start stage={args.stage} workers={args.workers} pid={os.getpid()}")
    if args.stage in ('gates','all'):
        gates(args.workers)
        if args.stage=='gates':return
    if not gates_passed():raise RuntimeError('pass/fail gates incomplete; portfolio stages stopped')
    if args.stage in ('1','all'):stage1(args.workers)
    if args.stage in ('2','all'):stage2()
    if args.stage in ('3','all'):
        selection=json.loads((RESULTS/'STAGE2_SHORTLIST.json').read_text(encoding='utf-8'))
        n=len(set(selection['shortlist'])|set(always_shown()))
        paths=final_path_count(args.workers,n)
        stage3(args.workers,paths)
        stage3_stress(args.workers,paths)
    if args.stage in ('4','all'):
        estimate=RESULTS/'RUNTIME_ESTIMATE.json'
        if not estimate.exists():raise RuntimeError('Stage 1 runtime estimate missing')
        paths=json.loads(estimate.read_text(encoding='utf-8'))['stage3_stage4_paths']
        stage4_addons(args.workers,paths)
        stage4_addon_stress(args.workers,paths)
        stage4_ma_stress(args.workers,paths)
        stage4_comm_stress(args.workers,paths)
        # [curated release] draft-tax cells (tax_run_v3) are not part of this release
        stage4_behaviors(args.workers,paths)
    render_tables()
    log('runner completed stage='+args.stage)


# Original public command-line block, preserved for source review.
# if __name__=='__main__':
#     try:main()
#     except Exception as exc:
#         log('runner failed '+repr(exc))
#         raise

if __name__ == '__main__':
    raise SystemExit('Research-review edition: batch execution disabled. Run python review/check_synthetic.py for bounded synthetic checks.')
