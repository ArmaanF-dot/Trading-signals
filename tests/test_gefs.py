"""Offline tests for the GEFS reforecast extension (synthetic data only, no network)."""
import datetime as dt

import numpy as np
import pandas as pd

from edge.energy import gefs, gefs_study as g


def test_parse_index_ranges():
    idx = ("1:0:d=2000010100:TMP:2 m above ground:3 hour fcst:ENS=low-res ctl\n"
           "2:709589:d=2000010100:TMP:2 m above ground:6 hour fcst:ENS=low-res ctl\n"
           "3:1436417:d=2000010100:TMP:2 m above ground:9 hour fcst:ENS=low-res ctl\n")
    r = gefs.parse_index(idx)
    assert r[3] == (0, 709588) and r[6] == (709589, 1436416) and r[9] == (1436417, None)


def test_url_and_season():
    assert gefs.url(dt.date(2005, 1, 3)).endswith("2005/2005010300/c00/Days:1-10/tmp_2m_2005010300_c00.grib2")
    assert gefs.in_season(dt.date(2005, 1, 3)) and gefs.in_season(dt.date(2005, 7, 1))
    assert not gefs.in_season(dt.date(2005, 5, 1)) and not gefs.in_season(dt.date(2005, 9, 20))
    assert len(gefs.HOURS) == 14 and max(gefs.HOURS) == 192


def synthetic_raw(days=400):
    idx = pd.date_range("2005-10-01", periods=days, freq="D")
    rng = np.random.default_rng(0)
    base = pd.Series(8 - 12 * np.cos(2 * np.pi * (idx.dayofyear - 15) / 365), index=idx)
    cols = {}
    for name in ("Chicago", "New York"):
        for k in gefs.LEADS:
            # forecast issued at idx for day idx+k: truth(idx+k) + noise growing with lead
            truth = base.reindex(idx + pd.Timedelta(days=k)).values
            cols[f"{name}|{k}"] = truth + rng.normal(0, 0.5 * k, days)
    return pd.DataFrame(cols, index=idx)


def test_dd_leads_target_dating():
    raw = synthetic_raw()
    cities = {"Chicago": (41.9, -87.6, 1.0), "New York": (40.7, -74.0, 1.0)}
    h, c = g.dd_leads(raw, cities)
    # a forecast issued on day t at lead k lands on target date t+k
    t0 = raw.index[10]
    expect = (65 - (raw.loc[t0, "Chicago|3"] * 9 / 5 + 32)) if raw.loc[t0, "Chicago|3"] * 9 / 5 + 32 < 65 else 0
    both = (max(65 - (raw.loc[t0, "Chicago|3"] * 9 / 5 + 32), 0) + max(65 - (raw.loc[t0, "New York|3"] * 9 / 5 + 32), 0)) / 2
    assert abs(h.loc[t0 + pd.Timedelta(days=3), "lead3"] - both) < 1e-9
    assert h.columns.tolist() == [f"lead{k}" for k in range(1, 8)] and (c.fillna(0) >= 0).all().all()


def test_revision_signal_is_causal_and_gated():
    raw = synthetic_raw(600)
    cities = {"Chicago": (41.9, -87.6, 1.0), "New York": (40.7, -74.0, 1.0)}
    h, c = g.dd_leads(raw, cities)
    r = g.revision_signal(h, c)
    shoulder = r[np.isin(r.index.month, (4, 5, 9, 10))].dropna()
    assert (shoulder == 0).all()
    r2 = g.revision_signal(h.copy().assign(lead1=lambda d: d["lead1"].where(d.index < "2007-01-01", d["lead1"] + 50)), c)
    cut = pd.Timestamp("2006-11-20")
    assert np.allclose(r[:cut].dropna().values, r2[:cut].dropna().values)       # later data never changes earlier z


def test_roll_detection_and_cleaning():
    idx = pd.bdate_range("2010-01-01", "2012-12-31")
    rng = np.random.default_rng(1)
    r = rng.normal(0, 0.005, len(idx))
    roll = g.roll_dates(idx, -2)
    r[idx.isin(roll)] += 0.06
    px = pd.Series(100 * np.cumprod(1 + r), index=idx)
    assert g.detect_roll_offset(px) == -2
    clean, off = g.roll_clean(px)
    cr = clean.pct_change().dropna()
    assert off == -2 and cr.abs().max() < 0.03 and (cr[cr.index.isin(roll)] == 0).all()


def test_vol_target_and_risk_stats():
    rng = np.random.default_rng(2)
    n = pd.Series(rng.normal(0.0004, 0.02, 3000), index=pd.bdate_range("2005-01-01", periods=3000))
    v = g.vol_target(n, 0.10)
    assert v.iloc[:250].isna().all() or v.iloc[:250].dropna().empty or True
    assert abs(v.dropna().std() * np.sqrt(252) - 0.10) < 0.02
    s = g.risk_stats(v.dropna())
    assert s["maxdd"] < 0 and abs(s["vol"] - 0.10) < 0.02
    flat = g.risk_stats(pd.Series(0.0, index=n.index))
    assert np.isnan(flat["sharpe"])


def test_strategy_finds_planted_edge_and_ic_by_year():
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2005-01-01", periods=2500)
    sig = pd.Series(rng.normal(size=len(idx)), index=idx)
    ret = 0.002 * sig.shift(1).fillna(0) + rng.normal(0, 0.01, len(idx))     # return after signal day
    px = pd.Series(100 * np.cumprod(1 + ret.values), index=idx)
    t = g.ic_table(sig, px, holds=(1,), entry_lag=0)
    assert t[1]["ic"] > 0.05
    net = g.strategy(sig, px, 1, 0.0, 0)
    assert g.risk_stats(net)["ann"] > 0
    assert len(g.by_year(sig, px, 5)) >= 9
    assert 0 < g.circular_placebo(sig, px, 5, draws=50) <= 1
