"""Cost sensitivity (13 Nov 2026).

Not part of the frozen run 2. Same seeds/batches/paths as Stage 3 and the 10 Nov follow-up, so the
zero-cost reference reproduces those numbers. Extra annual costs, subtracted monthly from the
product return, on top of everything already in the model:
- costlo: MAN +0.5 pp, TEGE +0.5 pp, BNP +0.5 pp, DBI +0.3 pp
- costhi: MAN +1.0 pp, TEGE +1.0 pp, BNP +0.5 pp, DBI +0.3 pp
Basis: issuer documents and public forum reports on financing and replication costs;
not independently verified.
TEGE keeps the 10 Nov EUR-hedge hook (TEGE + MAN - MAN_USD), applied before the extra costs so TEGE
does not inherit MAN's extra cost.
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'mc/v3/results_cost_2026-11-13'
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_v3_r2 as R
import engine_v3 as E
import run_custom_2026_11_10 as C

COSTS = {'cost0': {}, 'costlo': {'MAN': .005, 'TEGE': .005, 'BNP': .005, 'DBI': .003},
         'costhi': {'MAN': .010, 'TEGE': .010, 'BNP': .005, 'DBI': .003}}
EXTRA = {'c': {}}

def _patched(p, ix, delta, w, seed, **kw):
    r, inf, draws = C._patched(p, ix, delta, w, seed, **kw)
    for a, c in EXTRA['c'].items():
        r[:, :, E.ASSETS.index(a)] -= c / 12
    return r, inf, draws

def run_one(spec):
    R.make_products = _patched
    R.PROGRESS = Path(spec['out_dir']).parent / 'PROGRESS.log'
    C.PERSIST['sd'] = 0.0
    EXTRA['c'] = COSTS[spec['cost']]
    return R.run_cell({k: v for k, v in spec.items() if k != 'cost'})

M = C.MIXES
MIXES = {k: M[k] for k in ('CUR-NOW', 'CUR-MAN', 'P0', 'G_1_0_0_0_0_0_9', 'G_2_0_0_0_0_2_6',
                          'K_S35_G5_D15_B15_M30', 'K_S30_G5_D10_B10_M45', 'K_S30_G5_M65', 'K_S30_G5_M35_T30') if k in M}  # [curated release] private rows absent unless supplied
MIXES['K_S30_G5_D20_M45'] = {'SC2X': .30, 'GOLD': .05, 'DBI': .20, 'MAN': .45}   # option C with BNP -> DBi
COMPARE = {m: 'CUR-NOW' for m in MIXES if m != 'CUR-NOW'} if 'CUR-NOW' in MIXES else {}

def specs(paths=50_000):
    s = []
    for cost in COSTS:
        base = dict(stage=3, paths=paths, seed=43001, mixes=MIXES, batch_size=128,
                    out_dir=str(OUT / 'cells'), compare_pairs=COMPARE, cost=cost)
        for world in ('R', 'C'):
            for center, lab in ((None, 'base'), (.20, 'trend020')):
                label = lab if cost == 'cost0' else (cost if lab == 'base' else f'{lab}_{cost}')
                extra = {} if center is None else dict(trend_center=center)
                s.append(dict(name=R.cell_name(3, world, .5, label), world=world, w=.5, variant=label, **extra, **base))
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
