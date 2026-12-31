"""Protocol v3 §2 manager transform and §5 portfolio definitions.

No account/scenario runner. Source: MC_PROTOCOL_v3_FROZEN.md at 0752444.
"""
from itertools import product
from pathlib import Path
import json
import numpy as np
import pandas as pd

VOL = .12  # [choice] frozen §2 annual volatility target
COEFFICIENT_SQUARES = {"base": (.30, .35, .35), "rho80": (.30, .50, .20)}


def era_neutral_trend(panel, sharpe):
    """Shift each specified era's arithmetic mean, retaining historical deviations.

    The input is the full-panel 12% transform inherited from v2.1. Each
    era's own volatility determines its mean shift so its Sharpe hits the
    requested value exactly. No per-era volatility rescaling is introduced.
    """
    z = panel.trend_z.copy()
    eras = (z.index < pd.Period("1998-01", "M"),
            z.index >= pd.Period("1998-01", "M"))
    for mask in eras:
        if not mask.any():
            raise ValueError("era-neutral transform requires both full-panel eras")
        era_vol = z.loc[mask].std(ddof=1) * np.sqrt(12)
        z.loc[mask] += sharpe * era_vol / 12 - z.loc[mask].mean()
    return z


def manager_excess(z, shared_noise, own_noise, target_mean, sensitivity="base"):
    """§2 monthly excess return; noises have the same units as z.

    The mean restoration uses the full-panel target, never an event/subset mean.
    Callers supply zero-mean noise with monthly SD 12%/sqrt(12).
    """
    a, c, d = np.sqrt(COEFFICIENT_SQUARES[sensitivity])
    return a * np.asarray(z) + c * shared_noise + d * own_noise + (1-a)*target_mean


def legacy_grid():
    sleeves = ("SC2X", "EQ", "NTSG", "TR", "DTEH")
    return {"G_" + "_".join(map(str, q)): dict(zip(sleeves, np.asarray(q)/10))
            for q in product(range(11), repeat=5) if sum(q) == 10}


def grid():
    sleeves = ("SC2X", "EQ", "NTSG", "TR", "DTEH", "GOLD", "MAN")
    return {"G_" + "_".join(map(str, q)): dict(zip(sleeves, np.asarray(q)/10))
            for q in product(range(11), repeat=7) if sum(q) == 10}


def user_comparator():
    """[curated release] Optional comparator supplied by the user; never shipped.

    Create comparator_weights.json in the model root (the folder holding mc/)
    with sleeve weights such as {"SC2X": 0.5, "EQ": 0.5}. Sleeve names follow
    engine_v3.ASSETS; "TR" means an equal DBi/BNP split. Weights are normalised.
    """
    path = Path(__file__).resolve().parents[3] / 'comparator_weights.json'
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding='utf-8'))
    total = float(sum(raw.values()))
    if total <= 0:
        raise ValueError('comparator weights must sum to a positive number')
    return {k: float(v) / total for k, v in raw.items()}


def always_shown():
    """Public always-shown benchmark mixes of the original second run.

    [curated release] The original set also held the author's actual holdings
    ("CUR-NOW") and five variants of them; those weights are withheld. A
    user-supplied comparator, if present, is added under the label CUR-NOW so
    the original paired-comparison code applies. Mixes are independent columns:
    adding or removing one does not change any other mix's simulated results.
    """
    shown = {"P0": {"EQ": 1.}}
    comparator = user_comparator()
    if comparator is not None:
        shown["CUR-NOW"] = comparator
    shown.update({"A": {"SC2X": .5, "TR": .5},
                  "EWS": {"SC2X": .25, "NTSG": .25, "TR": .25, "DTEH": .25},
                  "X100": {"SC2X": .5, "TR": .35, "DTEH": .15},
                  "C1": {"SC2X": .4, "NTSG": .3, "TR": .3},
                  "C2": {"SC2X": .3, "NTSG": .5, "TR": .2},
                  "D-C": {"SC2X": .5, "DTEH": .25, "TR": .25},
                  "G_6_0_0_4_0": {"SC2X": .6, "TR": .4},
                  "G_4_0_0_6_0": {"SC2X": .4, "TR": .6},
                  "G_3_0_0_7_0": {"SC2X": .3, "TR": .7},
                  "MAN100": {"MAN": 1.}})
    return shown
