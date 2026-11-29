import numpy as np
import pandas as pd

from edge import oil_tanks_multi as om


def fake_data(tmp_path, signal=True, seed=0):
    """Weekly EIA stocks, daily prices, and radar readings for 4 tanks (3 track fill, 1 does not)."""
    rng = np.random.default_rng(seed)
    fridays = pd.date_range("2016-01-01", "2025-12-26", freq="W-FRI")
    stocks = 40 + 12 * np.sin(np.arange(len(fridays)) / 15) + rng.normal(0, 0.5, len(fridays)).cumsum() * 0.1
    d = tmp_path / "oil"
    (d / "multi").mkdir(parents=True)
    pd.DataFrame({"date": fridays.strftime("%Y-%m-%d"), "stocks_kbbl": (stocks * 1000).round()}).to_csv(
        d / "cushing_weekly.csv", index=False)
    days = pd.bdate_range("2015-12-01", "2026-01-31")
    pd.DataFrame({"date": days.strftime("%Y-%m-%d"),
                  "wti": 60 * np.exp(rng.normal(0, 0.02, len(days)).cumsum()),
                  "brent": 65 * np.exp(rng.normal(0, 0.02, len(days)).cumsum())}).to_csv(d / "spot_daily.csv", index=False)
    passes = pd.date_range("2016-01-05", "2025-12-30", freq="6D")
    daily = pd.Series(stocks, index=fridays).resample("D").interpolate()
    s = daily.reindex(passes).ffill().bfill().to_numpy()
    rows = {"id": [f"S1_{i}" for i in range(len(passes))], "date": passes.strftime("%Y%m%d"), "platform": "S1A"}
    for k in range(1, 4):
        rows[f"v{k}"] = (-3 + (0.1 * s if signal else 0)) + rng.normal(0, 0.3, len(passes))
    rows["v4"] = -2 + rng.normal(0, 0.3, len(passes))
    pd.DataFrame(rows).to_csv(d / "multi" / "s1.csv.gz", index=False)
    return d


def test_ols_recovers_coefficients():
    x = np.arange(20.0)
    b, t, sig = om.ols(3 + 2 * x, np.column_stack([np.ones(20), x]))
    assert np.allclose(b, [3, 2]) and sig < 1e-6


def test_tank_estimates_pick_fill_tanks_and_recover_stocks(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "DATA", fake_data(tmp_path))
    _, daily = om.load_eia()
    df = om.load_readings("s1", daily)
    est, picked, n = om.tank_estimates(df, "v", "radar", 0)
    assert (picked, n) == (3, 4)
    cal, err = om.calibrate(est)
    assert err < 3 and np.corrcoef(cal["est"], cal["stocks"])[0, 1] > 0.9


def test_weekly_uses_only_readings_before_release():
    eia = pd.Series([40.0, 41.0, 43.0], index=pd.to_datetime(["2024-01-05", "2024-01-12", "2024-01-19"]))
    # A reading after the Tuesday following the Friday must not be used for that week.
    obs = pd.DataFrame({"dt": pd.to_datetime(["2024-01-11", "2024-01-17"]), "est": [41.0, 99.0], "var": [1.0, 1.0]})
    w = om.weekly(obs, eia)
    assert w.loc["2024-01-12", "n_obs"] == 1  # the 17th (Wednesday) is excluded for the 12th
    assert w.loc["2024-01-12", "level_chg"] > 0


def test_trade_is_short_on_builds_and_pays_costs():
    sig = pd.Series([1.0, -1.0, 0.0])
    ret = pd.Series([0.01, 0.01, 0.01])
    pnl = om.trade(sig, ret, 0.001)
    assert np.allclose(pnl, [-0.011, 0.009, 0.0])


def test_release_returns_land_on_wednesday(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "DATA", fake_data(tmp_path))
    rr = om.release_returns(pd.to_datetime(["2024-01-05"]))
    assert len(rr) == 1


def test_full_run_writes_report(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "DATA", fake_data(tmp_path))
    o = om.analyse()
    assert o["sensors"]["S1 radar mean"]["test_corr"] > 0.8
    p = om.write_report(o, tmp_path / "r.md")
    assert "Verdict" in p.read_text()


def test_no_signal_gives_no_edge(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "DATA", fake_data(tmp_path, signal=False))
    o = om.analyse()
    assert om.verdict(o).startswith("No")
