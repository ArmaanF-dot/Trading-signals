import numpy as np
import pandas as pd

from edge import satellite as s


def ndvi_frame(years=range(2000, 2012), doys=(193, 209)):
    rows = []
    for y in years:
        for d in doys:
            rows.append(dict(tile="h10v04", year=y, doy=d, ndvi=0.8 + (0.1 if y == 2011 else 0.0) + 0.001 * (y % 3), valid=1.0, n=1000))
    return pd.DataFrame(rows)


def test_anomaly_uses_only_past_years():
    a = s.ndvi_anomaly(ndvi_frame())
    assert a.year.min() == 2005  # needs five earlier years
    top = a[(a.year == 2011) & (a.doy == 209)].z.iloc[0]
    assert top > 5  # a clearly greener year stands out
    # changing a later year must not change an earlier score
    f = ndvi_frame()
    f.loc[f.year == 2011, "ndvi"] = 0.1
    b = s.ndvi_anomaly(f)
    assert np.isclose(a[a.year == 2008].z.values, b[b.year == 2008].z.values).all()


def test_public_date_lag():
    a = s.ndvi_anomaly(ndvi_frame())
    r = a.iloc[0]
    assert (r.public - r.start).days == s.PUBLIC_LAG


def test_futures_short_when_green():
    a = s.ndvi_anomaly(ndvi_frame()).assign(doy=209)
    idx = pd.bdate_range("2004-01-01", "2013-12-31")
    c = pd.Series(np.linspace(100, 50, len(idx)), index=idx)  # falling price
    f = s.futures_test(a.assign(z=2.0), {"ZC=F": c})
    assert (f.pnl > 0).all()  # short a falling market is profitable, net of the 0.2% cost


def test_mine_scores_and_events():
    rows = []
    for q in range(8):
        for k in range(3):
            rows.append(dict(mine="m", ticker="FCX", date=f"{2020 + q // 4}-{(q % 4) * 3 + 1 + k:02d}-10", moved=0.1 + 0.01 * k + 0.004 * (q % 3) + (0.2 if q == 7 else 0)))
    sc = s.mine_scores(pd.DataFrame(rows))
    assert sc.z.iloc[-1] > 3
    ev = pd.DataFrame(dict(ticker=["FCX"], filed=["2022-02-01"], ear=[0.0], excess_20d=[0.0]))
    out = s.mine_events(ev, sc)
    assert len(out) == 1 and str(out.q.iloc[0]) == "2021Q4"
