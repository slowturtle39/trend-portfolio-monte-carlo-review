"""Follow-up run (10 Nov 2026, after run 2): additional mixes on run 2's Stage 3 seeds.

Not part of the frozen run 2. Reuses run_v3_r2.run_cell unchanged, with two labelled hooks:
- TEGE is modelled as the EUR-hedged class: TEGE + (MAN - MAN_USD), i.e. the engine's hedge
  carry swapped in for TEGE's own manager (approximation; cross term manager x FX ignored).
- 'persist' cells add a per-path persistent alpha to MAN and to TEGE (independent, N(0, sd) per
  year, drawn once per path) to test single-manager shortfall that does not average out.
Same seed (43001), batch size (128) and paths (50,000) as Stage 3, so existing mixes reproduce
their Stage 3 numbers exactly in the base/trend cells (check printed at the end).
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'mc/v3/results_custom_2026-11-10'
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_v3_r2 as R
import engine_v3 as E

PERSIST = {'sd': 0.0}
_orig = E.make_products

def _patched(p, ix, delta, w, seed, **kw):
    r, inf, draws = _orig(p, ix, delta, w, seed, **kw)
    A = E.ASSETS
    t, m, mu = A.index('TEGE'), A.index('MAN'), A.index('MAN_USD')
    r[:, :, t] = r[:, :, t] + r[:, :, m] - r[:, :, mu]
    if PERSIST['sd'] > 0:
        a = np.random.default_rng(seed + 9_123_457).normal(0, PERSIST['sd'], (r.shape[0], 2))
        r[:, :, m] += a[:, 0:1] / 12
        r[:, :, t] += a[:, 1:2] / 12
    return r, inf, draws

def run_one(spec):
    R.make_products = _patched
    R.PROGRESS = Path(spec['out_dir']).parent / 'PROGRESS.log'
    PERSIST['sd'] = float(spec.get('persist_sd', 0.0))
    return R.run_cell(spec)

from model_core import user_comparator  # [curated release]
CUR = user_comparator()  # private original weights withheld; optional user file
MIXES = {
    # references (reproduce Stage 3)
    # [curated release] private CUR-NOW and CUR-MAN rows removed
    'P0': {'EQ': 1.0},
    'G_1_0_0_0_0_0_9': {'SC2X': .1, 'MAN': .9},
    'G_2_0_0_0_0_2_6': {'SC2X': .2, 'GOLD': .2, 'MAN': .6},
    'G_3_0_0_0_0_2_5': {'SC2X': .3, 'GOLD': .2, 'MAN': .5},
    'G_4_0_0_0_0_2_4': {'SC2X': .4, 'GOLD': .2, 'MAN': .4},
    # discussed split mixes (Man + DBi + BNP)
    'K_S35_G5_D15_B15_M30': {'SC2X': .35, 'GOLD': .05, 'DBI': .15, 'BNP': .15, 'MAN': .30},
    'K_S40_G5_D125_B125_M30': {'SC2X': .40, 'GOLD': .05, 'DBI': .125, 'BNP': .125, 'MAN': .30},
    'K_S30_G5_D10_B10_M45': {'SC2X': .30, 'GOLD': .05, 'DBI': .10, 'BNP': .10, 'MAN': .45},
    'K_S40_G10_D10_B10_M30': {'SC2X': .40, 'GOLD': .10, 'DBI': .10, 'BNP': .10, 'MAN': .30},
    'K_S30_G10_D10_B10_M40': {'SC2X': .30, 'GOLD': .10, 'DBI': .10, 'BNP': .10, 'MAN': .40},
    # concentrated with 5% gold
    'K_S30_G5_M65': {'SC2X': .30, 'GOLD': .05, 'MAN': .65},
    # two stacked managers (Man + TEGE), with and without DBi/BNP
    'K_S30_G5_M35_T30': {'SC2X': .30, 'GOLD': .05, 'MAN': .35, 'TEGE': .30},
    'K_S35_G5_M20_T20_D10_B10': {'SC2X': .35, 'GOLD': .05, 'MAN': .20, 'TEGE': .20, 'DBI': .10, 'BNP': .10},
    'K_S40_G5_M15_T15_D125_B125': {'SC2X': .40, 'GOLD': .05, 'MAN': .15, 'TEGE': .15, 'DBI': .125, 'BNP': .125},
}
# [curated release] the 'extra' factor-slice follow-up is not released
if CUR is not None:
    MIXES = {'CUR-NOW': CUR, **MIXES}
COMPARE = {m: 'CUR-NOW' for m in MIXES if m != 'CUR-NOW'} if 'CUR-NOW' in MIXES else {}

def specs(paths=50_000):
    s = []
    base = dict(stage=3, paths=paths, seed=43001, mixes=MIXES, batch_size=128, out_dir=str(OUT / 'cells'), compare_pairs=COMPARE)
    for world in ('R', 'C'):
        for w in (0., .5, 1.):
            s.append(dict(name=R.cell_name(3, world, w), world=world, w=w, **base))
        for center, label in ((.20, 'trend020'), (0., 'trend000')):
            s.append(dict(name=R.cell_name(3, world, .5, label), world=world, w=.5, variant=label, trend_center=center, **base))
    for center, label in ((None, 'persist2'), (.20, 'trend020_persist2')):
        extra = {} if center is None else dict(trend_center=center)
        s.append(dict(name=R.cell_name(3, 'R', .5, label), world='R', w=.5, variant=label, persist_sd=.02, **extra, **base))
    return s

# Original public command-line block, preserved for source review.
# if __name__ == '__main__':
#     workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
#     (OUT / 'cells').mkdir(parents=True, exist_ok=True)
#     todo = [x for x in specs() if not (OUT / 'cells' / (x['name'] + '.json')).exists()]
#     print(f'{len(todo)} cells to run', flush=True)
#     with ProcessPoolExecutor(max_workers=workers) as pool:
#         futs = {pool.submit(run_one, x): x['name'] for x in todo}
#         for f in as_completed(futs):
#             print(json.dumps(f.result()), flush=True)
#     print('ALL DONE', flush=True)

if __name__ == '__main__':
    raise SystemExit('Research-review edition: batch execution disabled. Run python review/check_synthetic.py for bounded synthetic checks.')
