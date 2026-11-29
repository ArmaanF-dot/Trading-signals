import numpy as np
import pandas as pd

from edge import energy_combo as ec


def test_fridays_picks_last_trading_day_of_week():
    days = pd.bdate_range("2024-01-01", "2024-01-31").drop(pd.Timestamp("2024-01-12"))  # a Friday holiday
    dec = ec.fridays(pd.Series(1.0, index=days))
    assert dec[pd.Timestamp("2024-01-12")] == pd.Timestamp("2024-01-11")
    assert dec[pd.Timestamp("2024-01-19")] == pd.Timestamp("2024-01-19")


def test_latest_before_never_uses_future_releases():
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2024-01-10", "2024-01-20"]))
    dec = pd.Series(pd.to_datetime(["2024-01-12", "2024-01-19"]), index=pd.to_datetime(["2024-01-12", "2024-01-19"]))
    out = ec.latest_before(s, dec)
    assert out.iloc[0] == 1.0 and np.isnan(out.iloc[1])  # 20th not yet out on the 19th; 10th too old


def test_seasonal_surprise_uses_previous_years_only():
    idx = pd.date_range("2010-01-01", periods=52 * 7, freq="W-FRI")
    stocks = pd.Series(np.tile(np.r_[np.arange(26), np.arange(26)[::-1]], 7).astype(float), index=idx)
    s = ec.seasonal_surprise(stocks)
    assert s.iloc[: 52 * 3].isna().all()
    assert np.allclose(s.iloc[52 * 3 + 1:].dropna(), 0)


def test_pnl_charges_costs_on_changes():
    pos = pd.Series([1.0, 1.0, -1.0])
    ret = pd.Series([0.01, 0.01, 0.01])
    assert np.allclose(ec.pnl(pos, ret, 0.002), [0.009, 0.01, -0.012])
