import pandas as pd

from edge.wacky import core, flu, hurricane


def test_moon_phase_known_dates():
    # 2024-04-08 was a new moon (solar eclipse); 2024-04-23 was a full moon
    s = core.moon_score(pd.to_datetime(["2024-04-08", "2024-04-23", "2024-04-15"]))
    assert list(s) == [1, -1, 0]


def test_epiweek_end():
    assert flu.epiweek_end(202401) == pd.Timestamp("2024-01-06")
    assert flu.epiweek_end(202053) == pd.Timestamp("2021-01-02")
    assert flu.epiweek_end(199740) == pd.Timestamp("1997-10-04")


def test_cloud_anomaly_is_causal():
    idx = pd.date_range("2000-01-01", periods=600)
    s = pd.Series(4.0, index=idx)
    s.iloc[::7] = 8.0
    a = core.cloud_anomaly(s)
    b = core.cloud_anomaly(s.where(s.index <= idx[400]))
    assert a.loc[:idx[400]].equals(b.loc[:idx[400]])


def test_timing_stats_costs():
    r = pd.Series([0.01, -0.01, 0.01, -0.01])
    st = core.timing_stats(r, pd.Series([1, 1, 1, 1.0]), cost=0.0)
    assert abs(st["ann_excess"]) < 1e-12
    st2 = core.timing_stats(r, pd.Series([1, 0, 1, 0.0]), cost=0.001)
    assert st2["trades_per_yr"] > 0


def test_us_landfall_filter_from_cache():
    e = hurricane.events()
    names = set(e.loc[e["kind"] == "landfall", "name"])
    assert {"KATRINA", "ANDREW", "MICHAEL", "IAN"} <= names
    assert "KYLE" not in names  # 2008 landfall was in Nova Scotia


def test_entry_dates_skip_gaps():
    from edge.wacky import harness as H
    trading = pd.DatetimeIndex(["2001-09-17", "2001-09-18"])
    out = H.entry_dates(pd.DatetimeIndex(["2000-12-20", "2001-09-14"]), trading)
    assert pd.isna(out[0]) and out[1] == pd.Timestamp("2001-09-17")


def test_eval_events_declusters():
    from edge.wacky import harness as H
    idx = pd.bdate_range("2010-01-01", periods=300)
    p = pd.Series(range(100, 400), index=idx, dtype=float)
    rows = H.eval_events("x", ["2010-03-01", "2010-03-03", "2010-06-01"], p, None, "2011-01-01", horizons=(5,))
    assert rows[0]["n"] == 2


def test_anomaly_same_period_is_causal():
    from edge.wacky import harness as H
    idx = pd.date_range("2000-01-31", periods=12 * 8, freq="ME")
    s = pd.Series(range(len(idx)), index=idx, dtype=float)
    key = pd.Series(idx.month, index=idx)
    a = H.anomaly_same_period(s, key, years=3)
    b = H.anomaly_same_period(s.iloc[:60], key.iloc[:60], years=3)
    assert a.iloc[:60].equals(b)


def test_placebo_same_season_runs():
    from edge.wacky import harness as H
    idx = pd.bdate_range("2010-01-01", periods=400)
    p = pd.Series(100 * (1.0005 ** pd.Series(range(400))).values, index=idx)
    out = H.placebo_same_season("x", ["2010-03-01", "2010-08-02"], p, None, 5, n_perm=50)
    assert out["n"] == 2 and 0 <= out["p"] <= 1


def test_late_filer_letter_flag_only_uses_prior_letters():
    import pandas as pd
    from edge.wacky import ideas5
    d = pd.to_datetime
    e = pd.DataFrame({"ticker": ["A", "A", "B", "B"], "form": ["UPLOAD", "NT 10-K", "NT 10-Q", "UPLOAD"],
                      "date": d(["2020-01-10", "2020-06-01", "2020-06-01", "2020-07-01"])})
    out = ideas5.late_filers(e).set_index("ticker")["letter"]
    assert bool(out["A"]) and not bool(out["B"])  # B's letter came after the late notice


def test_latefile_log_rule_and_return_fill():
    import pandas as pd
    from edge.wacky import latefile_log as L
    d = pd.DataFrame({"cik": [1, 1, 2, 3, 3], "form": ["UPLOAD", "NT 10-Q", "NT 10-K", "NT 10-Q", "UPLOAD"],
                      "date": pd.to_datetime(["2026-03-01", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-20"])})
    q = L.qualifying(d)
    assert list(q["cik"]) == [1]  # cik 2 has no letter, cik 3's letter came after
    idx = pd.bdate_range("2026-10-01", periods=120)
    up = pd.Series(range(100, 220), index=idx, dtype=float)
    flat = pd.Series(100.0, index=idx)
    log = L.update(pd.DataFrame(columns=L.COLS), q, {1: "AAA"}, px=lambda s: up if s == "AAA" else flat)
    assert log.loc[0, "entry"] == "2026-11-03" and log.loc[0, "vs_iwm_60"] > 0


def test_batch8_anomaly_helper_constant_series():
    from edge.wacky import harness as H
    idx = pd.date_range("2018-01-07", periods=300, freq="W-SUN")
    s = pd.Series(1.0, index=idx)
    k = pd.Series(idx.isocalendar().week.to_numpy().astype(int).clip(max=52), index=idx)
    a = H.anomaly_same_period(s, k, years=5, min_years=2)
    assert a.dropna().abs().max() < 1e-12


def test_first_per_ticker_gap():
    import pandas as pd
    from edge.wacky import ideas7
    ev = pd.DataFrame({"ticker": ["A", "A", "A", "B"], "date": pd.to_datetime(["2020-01-01", "2020-06-01", "2022-06-01", "2020-02-01"])})
    out = ideas7.first_per_ticker(ev, 365)
    assert list(out["date"].dt.year) == [2020, 2020, 2022]  # A's second event is 5 months after the first


def test_batch9_circular_shift_placebo_runs():
    import numpy as np
    from edge.wacky import ideas9
    idx = pd.bdate_range("2010-01-01", periods=1500)
    rng = np.random.default_rng(0)
    p = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, len(idx))), index=idx)
    sig = pd.Series(rng.normal(size=len(idx)), index=idx)
    ideas9.PLACEBOS.clear()
    rows = ideas9.ts_test("t", sig, p, None, "2014-01-01", (5,), 5)
    assert rows and len(ideas9.PLACEBOS) == 1 and 0 <= ideas9.PLACEBOS[0]["p (placebo t >= real)"] <= 1
