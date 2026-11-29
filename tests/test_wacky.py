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
