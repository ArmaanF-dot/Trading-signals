import numpy as np
import pandas as pd

from edge import oil_tanks_global as og


def fake(tmp_path, signal=True, seed=1):
    """Cushing-style weekly stocks; three hubs of radar readings; daily prices."""
    rng = np.random.default_rng(seed)
    d = tmp_path / "oil"
    (d / "global").mkdir(parents=True)
    (d / "multi").mkdir()
    fridays = pd.date_range("2016-01-01", "2025-12-26", freq="W-FRI")
    stocks = 40 + 10 * np.sin(np.arange(len(fridays)) / 20)
    pd.DataFrame({"date": fridays.strftime("%Y-%m-%d"), "stocks_kbbl": stocks * 1000}).to_csv(
        d / "cushing_weekly.csv", index=False)
    days = pd.bdate_range("2015-12-01", "2026-01-31")
    pd.DataFrame({"date": days.strftime("%Y-%m-%d"),
                  "wti": 60 * np.exp(rng.normal(0, 0.02, len(days)).cumsum()),
                  "brent": 65 * np.exp(rng.normal(0, 0.02, len(days)).cumsum())}).to_csv(d / "spot_daily.csv", index=False)
    daily = pd.Series(stocks, index=fridays).resample("D").interpolate()
    for hub in ("cushing", "rotterdam", "fujairah", "singapore"):
        passes = pd.date_range("2016-01-05", "2025-12-20", freq="6D")
        s = daily.reindex(passes).ffill().bfill().to_numpy()
        rows = {"id": [f"{hub}{i}" for i in range(len(passes))], "date": passes.strftime("%Y%m%d"),
                "orbit": np.where(np.arange(len(passes)) % 2, "a1", "d2")}
        for k in range(1, 13):  # backscatter falls as stocks rise (roof higher)
            rows[f"x{k}"] = 2 - (0.1 * s if signal and k <= 8 else 0) + rng.normal(0, 0.3, len(passes))
        path = d / "multi" / "s1.csv.gz" if hub == "cushing" else d / "global" / f"{hub}_s1.csv.gz"
        pd.DataFrame(rows).to_csv(path, index=False)
    return d


def test_index_tracks_stocks_without_training(tmp_path, monkeypatch):
    monkeypatch.setattr(og, "DATA", fake(tmp_path))
    ix, n = og.fill_index(og.load_hub("cushing"))
    c = og.check(ix, og.weekly_truth("cushing_weekly.csv"))
    assert n == 12 and c["level_corr"] > 0.8  # sign comes out right with no stock data


def test_backtest_shorts_builds_and_charges_on_changes():
    idx = pd.date_range("2020-01-31", periods=4, freq="ME")
    sig = pd.Series([1.0, 1.0, -1.0, 1.0], idx)
    ret = pd.Series([0.0, 0.02, 0.02, 0.02], idx)
    pnl = og.backtest(sig, ret, 0.01)
    # month 2: short (-0.02) and opening costs 0.5 of a round trip; month 3 still short; month 4 flips long
    assert np.allclose(pnl.to_numpy(), [-0.025, -0.02, 0.01])


def test_full_run_and_report(tmp_path, monkeypatch):
    monkeypatch.setattr(og, "DATA", fake(tmp_path))
    o = og.analyse()
    assert set(o["hubs"]) == {"cushing", "rotterdam", "fujairah", "singapore"}
    assert o["global_months"] > 100
    p = og.write_report(o, tmp_path / "r.md")
    assert "Verdict" in p.read_text()
