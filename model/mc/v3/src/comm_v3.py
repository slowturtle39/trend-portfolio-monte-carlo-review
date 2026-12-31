"""AQR equal-weight commodity excess returns and v3-18's seven-month fill."""
from datetime import datetime,timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
SOURCE=ROOT/'mc/v3/data/AQR_Commodities_Long_Run_Monthly.xlsx'
SOURCE_SHA256='eeb89c65fa7dca2bfbbebb7af2cbecade7b470d6a4da52883e9413a162b5fe75'
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
PANEL=pd.period_range('1971-02','2025-12',freq='M')


@lru_cache(maxsize=1)
def comm_panel():
    """Return monthly USD excess proxy; 2025-06..12 equal observed panel mean."""
    if not SOURCE.exists():
        # [curated release] optional input: zero-excess placeholder; COMM must not be
        # given weight. Other products use separate random streams and are unaffected.
        return np.zeros(len(PANEL)),dict(source_sha256=None,observed_months=0,
            filled_monthly_excess=0.,fill_label='ABSENT: AQR file not supplied; placeholder only')
    if sha256(SOURCE.read_bytes()).hexdigest()!=SOURCE_SHA256:
        raise ValueError('AQR COMM source hash changed; verify official coverage before running')
    with zipfile.ZipFile(SOURCE) as book:
        sheet=ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
    observed={}
    for row in sheet.findall('.//m:sheetData/m:row',NS):
        cells={cell.get('r').rstrip('0123456789'):cell.findtext('m:v',None,NS)
               for cell in row}
        if not cells.get('A') or not cells.get('B'):continue
        serial=float(cells['A'])
        if serial<25000:continue  # pre-panel data include non-date historic labels
        month=pd.Period(datetime(1899,12,30)+timedelta(days=serial),freq='M')
        if month in PANEL:
            if month in observed:raise ValueError('duplicate AQR COMM month')
            observed[month]=float(cells['B'])
    expected=pd.period_range('1971-02','2025-05',freq='M')
    if set(observed)!=set(expected):
        missing=sorted(set(expected)-set(observed))
        raise ValueError(f'AQR COMM covered-month mismatch: {missing[:4]}')
    historical=np.asarray([observed[month] for month in expected],dtype=float)
    if not np.isfinite(historical).all() or (historical<=-1).any():
        raise ValueError('invalid AQR COMM excess return')
    mean=float(historical.mean())
    full=np.asarray([observed.get(month,mean) for month in PANEL],dtype=float)
    if not np.isclose(full.mean(),mean,rtol=0,atol=1e-15):
        raise ValueError('v3-18 fill changed COMM source mean')
    metadata=dict(source_sha256=SOURCE_SHA256,observed_months=len(expected),
                  observed_first=str(expected[0]),observed_last=str(expected[-1]),
                  filled_months=[str(month) for month in PANEL[len(expected):]],
                  filled_monthly_excess=mean,
                  fill_label='filled; v3-18 own observed-panel mean, level-neutral',
                  proxy_limit='AQR equal-weight basket, not ICOM/CMOD Bloomberg Commodity index')
    return full,metadata
