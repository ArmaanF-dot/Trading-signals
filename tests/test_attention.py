import numpy as np
import pandas as pd

from edge import attention as at


def test_cik_articles_pads_and_decodes():
    csv = "cik,article\n320193,https://en.wikipedia.org/wiki/Apple_Inc.\n320193,https://en.wikipedia.org/wiki/Other\n78003,https://en.wikipedia.org/wiki/Pfizer%E2%80%99s\nabc,https://en.wikipedia.org/wiki/Bad\n"
    m = at.cik_articles(csv)
    assert list(m["cik"]) == ["0000320193", "0000078003"]
    assert m.iloc[0]["title"] == "Apple_Inc." and m.iloc[1]["title"] == "Pfizer’s"


def test_parse_pageviews():
    js = {"items": [{"timestamp": "2020010200", "views": 5}, {"timestamp": "2020010100", "views": 3}]}
    s = at.parse_pageviews(js)
    assert list(s.values) == [3.0, 5.0] and s.index[0] == pd.Timestamp("2020-01-01")
    assert at.parse_pageviews({}).empty


def test_signals_use_only_data_before_lag():
    idx = pd.date_range("2019-01-01", "2021-12-31")
    views = pd.Series(100.0, index=idx)
    filed = pd.Timestamp("2021-06-30")
    views.loc[filed - pd.Timedelta(days=2):] = 1e6  # spike inside the lag must be ignored
    s = at.signals_for(views, filed)
    assert abs(s["yoy"]) < 1e-12 and abs(s["qoq"]) < 1e-12
    views.loc[filed - pd.Timedelta(days=30):filed - pd.Timedelta(days=3)] = 200.0
    s = at.signals_for(views, filed)
    assert np.isclose(s["yoy"], np.log(2))


def test_signals_need_history_and_volume():
    idx = pd.date_range("2021-01-01", "2021-12-31")
    s = at.signals_for(pd.Series(100.0, index=idx), pd.Timestamp("2021-12-01"))
    assert np.isnan(s["yoy"])  # no year-earlier window
    idx = pd.date_range("2019-01-01", "2021-12-31")
    s = at.signals_for(pd.Series(1.0, index=idx), pd.Timestamp("2021-12-01"))
    assert np.isnan(s["yoy"]) and np.isnan(s["qoq"])  # below the view floor


def test_quintiles_use_past_events_only():
    filed = pd.date_range("2020-01-01", periods=300, freq="D")
    ev = pd.DataFrame({"filed": filed, "x": np.arange(300, dtype=float)})
    q = at.add_signal_quintiles(ev, "x", days=91, min_n=50)
    assert q.iloc[:50].isna().all()
    # rising signal: each new value beats every past value, so it lands in Q5
    assert (q.iloc[100:] == 5).all()


def test_report_and_verdict_on_noise():
    rng = np.random.default_rng(0)
    n = 4000
    filed = pd.to_datetime("2017-01-01") + pd.to_timedelta(rng.integers(0, 3000, n), unit="D")
    ev = pd.DataFrame({"filed": filed, "yoy": rng.normal(size=n), "qoq": rng.normal(size=n),
                       "ear": rng.normal(0, 0.05, n), "excess_20d": rng.normal(0, 0.08, n),
                       "excess_60d": rng.normal(0, 0.12, n), "cost": 0.004}).sort_values("filed").reset_index(drop=True)
    for s in at.SIGNALS:
        ev[f"q_{s}"] = at.add_signal_quintiles(ev, s)
    txt = at.report(ev, {"events": n, "cos": 10, "mapped_cos": 5, "mapped_events": n})
    assert "## Verdict" in txt and "No edge" in txt
