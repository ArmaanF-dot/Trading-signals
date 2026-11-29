import numpy as np
import pandas as pd

import config
from edge import multifactor as mf
from edge import quality_value as qv
from tests.test_quality_value import COMPANYFACTS


def _months(n, start="2015-01"):
    return pd.period_range(start, periods=n, freq="M")


def test_rank_z_centred_and_keeps_nan():
    z = mf.rank_z(pd.Series([3.0, 1.0, np.nan, 2.0], index=list("abcd")))
    assert np.isnan(z["c"])
    assert z["a"] > z["d"] > z["b"]
    assert abs(z.dropna().mean()) < 1e-12


def test_factor_scores_composite_and_min_factors():
    raw = pd.DataFrame({"mom": [3, 2, 1, np.nan], "rev": [1, 2, 3, np.nan], "lowvol": [3, 2, 1, 5],
                        "bm": [1, 2, 3, 4], "ep": [1, 2, 3, np.nan], "gpa": [3, 2, 1, np.nan], "roa": [3, np.nan, 1, np.nan]},
                       index=list("abcd"), dtype=float)
    z = mf.factor_scores(raw, mf.FACTORS["us_large"], 4)
    assert "d" not in z.index  # only lowvol, value: 2 factors
    assert list(z.columns) == ["mom", "rev", "lowvol", "value", "quality", "ew"]
    assert z["ew"].idxmax() == "a"  # a wins mom, lowvol, quality


def test_ic_weights_use_only_past_months():
    months = _months(30)
    tickers = [f"T{i}" for i in range(40)]
    rng = np.random.default_rng(0)
    rets = pd.DataFrame(rng.normal(0, 0.05, (31, 40)), index=_months(31), columns=tickers)
    scores = {}
    for m in months:
        good = rets.loc[m + 1] if m + 1 in rets.index else pd.Series(0.0, index=tickers)
        df = pd.DataFrame({"a": mf.rank_z(good), "b": mf.rank_z(pd.Series(rng.normal(size=40), index=tickers))})
        scores[m] = df
    ic = mf.add_ic_weighted(scores, rets, ["a", "b"], 36)
    assert ic["a"].dropna().min() > 0.99  # "a" is next month's return by construction
    # with < 12 past months the weights are equal; later "a" dominates
    first = scores[months[0]]
    assert np.allclose(first["icw"], first[["a", "b"]].mean(axis=1))
    late = scores[months[-1]]
    assert late["icw"].corr(late["a"]) > 0.9


def test_long_short_costs_and_carry():
    months = _months(4)
    tickers = list("abcdef")
    rets = pd.DataFrame(0.0, index=months, columns=tickers)
    rets["a"], rets["f"] = 0.02, -0.01
    scores = {m: pd.DataFrame({"ew": pd.Series([6, 5, 4, 3, 2, 1], index=tickers, dtype=float)}) for m in months[:3]}
    top, bottom, sizes, uni = mf.legs(scores, "ew", 1, rets, 2)
    df = mf.run_long_short(top, bottom, sizes, uni, rets, 1, {"low": (0.01, 0.12), "retail_2": (0.02, 0.24)})
    assert len(df) == 3
    assert np.allclose(df["ls_gross"], 0.03)
    first = df.iloc[0]  # both legs built from cash: turnover 1 each
    assert np.isclose(first["ls_net_low"], 0.03 - 2 * 0.01 / 2 - 0.01)
    assert np.isclose(df.iloc[1]["ls_net_retail_2"], 0.03 - 0.02)  # no turnover later, only carry
    assert np.isclose(first["lo_net_low"], 0.02 - 0.005)


def test_run_universe_finds_a_planted_signal():
    rng = np.random.default_rng(1)
    months = _months(60, "2012-01")
    tickers = [f"T{i}" for i in range(300)]
    mom = pd.DataFrame(rng.normal(size=(60, 300)), index=months, columns=tickers)
    rets = 0.01 * mom.shift(1) + pd.DataFrame(rng.normal(0, 0.02, (60, 300)), index=months, columns=tickers)
    raw = {m: pd.DataFrame({"mom": mom.loc[m], "rev": rng.normal(size=300), "lowvol": rng.normal(size=300)})
           for m in months[:-1]}
    res, ic = mf.run_universe("uk", raw, rets, "2014-01")
    df = res[("ew", 50, 1)]
    assert df["ls_gross"].mean() > 0.005
    assert ic["mom"].mean() > 0.2 and abs(ic["rev"].mean()) < 0.1


def test_parse_chart_volume_and_uk_symbols():
    js = {"chart": {"result": [{"timestamp": [1420070400, 1422748800],
                                "indicators": {"quote": [{"close": [10.0, 11.0], "volume": [100, 200]}],
                                               "adjclose": [{"adjclose": [9.0, 10.0]}]},
                                "events": {"splits": {"1": {"date": 1422748800, "numerator": 2, "denominator": 1}}}}]}}
    adj, close, vol, splits = mf.parse_chart(js)
    assert list(vol) == [100, 200] and str(vol.index[0]) == "2015-01"
    assert splits[0][1] == 2
    syms = mf.uk_symbols("ticker,company,sector,index\nBT.A,BT,Telecoms,FTSE 100\nSMT,Scottish Mortgage,Investment Trusts,FTSE 100\nRR.,Rolls,Aero,FTSE 100\n")
    assert syms == {"BT.A": "BT-A.L", "RR.": "RR.L"}


def test_us_raw_panels_filters_and_point_in_time(monkeypatch):
    months = pd.PeriodIndex(["2021-01", "2021-02", "2021-03", "2021-04"], freq="M")
    close = pd.DataFrame({"AAA": [100.0] * 4, "BBB": [100.0] * 4, "CCC": [1.0] * 4}, index=months)
    vol = pd.DataFrame({"AAA": [1e3] * 4, "BBB": [1e9] * 4, "CCC": [1e9] * 4}, index=months)
    px = {"adj": close, "close": close, "volume": vol, "splits": {}}
    facts = {c: qv.Facts(qv.tidy_facts(COMPANYFACTS)) for c in "123"}
    monkeypatch.setattr(config, "MF_SMID_MCAP", (1e2, 1e5))  # fixture company has ~15 shares x $100
    monkeypatch.setattr(config, "QV_MIN_MCAP", 1.0)
    members = {m: frozenset({"AAA"}) for m in months}
    large, smid = mf.us_raw_panels(px, facts, {"AAA": "1", "BBB": "2", "CCC": "3"}, members, months, {"BBB", "CCC"})
    m = pd.Period("2021-03", "M")
    assert list(large[m].index) == ["AAA"]  # member: no liquidity filter
    assert list(smid[m].index) == ["BBB"]  # CCC fails the $3 price filter
    assert np.isclose(large[m].at["AAA", "roa"], 100 / 2000)  # 2020 10-K filed 2021-02-20
    assert pd.Period("2021-01", "M") not in large  # no cover-page shares filed yet, so no market cap


def test_report_renders():
    rng = np.random.default_rng(2)
    months = _months(80, "2012-01")
    tickers = [f"T{i}" for i in range(300)]
    rets = pd.DataFrame(rng.normal(0.01, 0.05, (80, 300)), index=months, columns=tickers)
    raw = {m: pd.DataFrame({f: rng.normal(size=300) for f in ("mom", "rev", "lowvol")}, index=tickers) for m in months[:-1]}
    res, ic = mf.run_universe("uk", raw, rets, "2018-07")
    sec = mf.universe_section("uk", res, ic, {"notes": ["x"]}, "2018-07")
    md = mf.report({"uk": (sec, mf._summary(res, "uk"))}, "2018-07")
    assert "NO EDGE" in md and "| icw | 50 | 3 |" in md
