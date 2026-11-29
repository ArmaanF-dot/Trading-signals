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
