"""Frozen v3-2 same-date anchor validation; no network requests.

All observations are read from the saved §10 source files.  UK and Japanese
rates are deliberately not used for the forward NTSG bond anchor.
"""
from pathlib import Path
import hashlib
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / 'mc/v3/data'
DATE = '2026-09-30'


def observation(file, date_col, value_col):
    frame = pd.read_csv(DATA / file, comment='#')
    row = frame.loc[frame[date_col].astype(str) == DATE, value_col]
    if len(row) != 1:
        raise ValueError(f'{file}: expected exactly one {DATE} observation; got {len(row)}')
    return float(row.iloc[0])


def anchors():
    manifest = json.loads((DATA / 'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
    used = ('US_10Y', 'US_CASH', 'DE_10Y', 'DE_30Y', 'EUR_CASH')
    hashes = {}
    for name in used:
        row = next(x for x in manifest if x['name'] == name)
        path = ROOT / row['file']
        raw = path.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        normalized = hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest()
        if row['sha256'] not in (actual, normalized) or not row['accepted']:
            raise ValueError(f'unvalidated §10 input: {name}')
        hashes[name] = dict(local_sha256=actual, source_manifest_sha256=row['sha256'],
                            local_line_ending_conversion=actual != row['sha256'])
    us10 = observation('US_10Y.csv', 'observation_date', 'DGS10')
    sofr = observation('US_CASH.csv', 'observation_date', 'SOFR')
    de10 = observation('DE_10Y.csv', 'Unnamed: 0', 'BBSSY.D.REN.EUR.A630.000000WT1010.A')
    de30 = observation('DE_30Y.csv', 'Unnamed: 0', 'BBSSY.D.REN.EUR.A640.000000WT3030.A')
    estr = observation('EUR_CASH.csv', 'TIME_PERIOD', 'OBS_VALUE')
    # Decimal annual yields; the source files report percent.
    ntsg = ((us10-sofr)*79 + (de10-estr)*11)/90/100
    dteh = (5.68-sofr)/100  # [source] issuer factsheet yield to worst, 30 Sep 2026.
    eur25 = (de30-estr)/100
    if not all(-.10 < x < .20 for x in (ntsg, dteh, eur25)):
        raise ValueError('same-date anchor unit/range check failed')
    return dict(date=DATE, ntsg_excess=ntsg, dteh_excess=dteh,
                eur25_excess=eur25, us10_percent=us10, sofr_percent=sofr,
                de10_percent=de10, de30_percent=de30, estr_percent=estr,
                dteh_issuer_ytw_percent=5.68,
                omitted_from_ntsg_forward=['Japan: cash source incomplete', 'UK: BoE blocked'],
                robeco_crosscheck='approximately zero [source]; not substituted', hashes=hashes)


if __name__ == '__main__':
    print(json.dumps(anchors(), indent=2))
