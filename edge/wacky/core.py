"""Shared helpers for the wacky studies: loading the cache, moon phase, cloud anomaly, NW t-stats, cost-aware strategy stats."""
from pathlib import Path

import numpy as np
import pandas as pd

C = Path("data/wacky_cache")
SYNODIC = 29.530588853
NEW_MOON_REF = pd.Timestamp("2000-01-06 18:14")  # a known new moon (UTC)


def px(sym: str, col: str = "adj") -> pd.Series:
    d = pd.read_csv(C / f"px_{sym.replace('^', '_')}.csv", index_col=0, parse_dates=True)
    return d[col].astype(float)


def moon_age(dates) -> np.ndarray:
    """Days since the last new moon (0 .. 29.53) at noon UTC on each date."""
    t = pd.DatetimeIndex(dates) + pd.Timedelta(hours=12)
    return ((t - NEW_MOON_REF) / pd.Timedelta(days=1)) % SYNODIC


def moon_score(dates, window: float = 3.0) -> np.ndarray:
    """+1 within `window` days of a new moon, -1 within `window` days of a full moon, else 0."""
    a = moon_age(dates)
    to_new = np.minimum(a, SYNODIC - a)
    to_full = np.abs(a - SYNODIC / 2)
    return np.where(to_new <= window, 1, np.where(to_full <= window, -1, 0))


def cloud_anomaly(s: pd.Series) -> pd.Series:
    """Causal standardised cloud anomaly: today's morning cover minus its trailing 30-day mean,
    over the trailing 365-day standard deviation. Robust to station/instrument level shifts."""
    s = s.astype(float)
    mu = s.shift(1).rolling(30, min_periods=20).mean()
    sd = s.shift(1).rolling(365, min_periods=200).std()
    return (s - mu) / sd


def clean_london(s: pd.Series) -> pd.Series:
    """Heathrow GF1 is coded as all zeros for long spells around 2015-2023; blank months whose mean < 1.5 oktas."""
    m = s.groupby(s.index.to_period("M")).transform("mean")
    return s.where(m >= 1.5)


def nw_t(x, lags: int = 0) -> float:
    """Newey-West t-stat of the mean of x."""
    x = np.asarray(pd.Series(x).dropna(), dtype=float)
    n = len(x)
    if n < 10:
        return float("nan")
    e = x - x.mean()
    v = e @ e / n
    for L in range(1, lags + 1):
        v += 2 * (1 - L / (lags + 1)) * (e[L:] @ e[:-L]) / n
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else float("nan")


def timing_stats(ret: pd.Series, pos: pd.Series, cost: float, periods: int = 252) -> dict:
    """Daily strategy holding `pos` (in {-1,0,1}) of an asset with simple returns `ret`.
    cost = one-way cost charged on each unit change of position. Returns annualised figures vs buy-and-hold."""
    pos = pos.reindex(ret.index).fillna(0)
    turn = pos.diff().abs().fillna(pos.abs())
    strat = pos * ret - turn * cost
    ex = strat - ret
    return {"ann_ret": strat.mean() * periods, "bh_ret": ret.mean() * periods,
            "ann_excess": ex.mean() * periods, "t_excess": nw_t(ex, 5),
            "sharpe": strat.mean() / strat.std() * np.sqrt(periods) if strat.std() > 0 else np.nan,
            "trades_per_yr": turn.sum() / (len(ret) / periods), "time_in": (pos != 0).mean(), "days": len(ret)}


def fwd_ret(p: pd.Series, h: int) -> pd.Series:
    """Simple return from close t to close t+h (trading days)."""
    return p.shift(-h) / p - 1
