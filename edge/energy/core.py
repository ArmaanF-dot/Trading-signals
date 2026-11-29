"""Weather and storage signals for US natural gas, plus the evaluation harness.

Everything is causal: normals use only earlier years, the storage model is refitted on an expanding
window, and every signal is dated by the day its information became public. Entry is the *next*
close after that day, so a signal never trades on a price that already contained it.
"""
import numpy as np
import pandas as pd

WINTER = (11, 12, 1, 2, 3)
SUMMER = (6, 7, 8)


# ---------- normals ----------
def causal_normals(s: pd.Series, years_back: int = 10, min_years: int = 5, half_window: int = 3) -> pd.Series:
    """For each date: mean of the same calendar day (+-half_window days) over the previous `years_back` years.
    Uses only years strictly before the date's year. NaN until min_years of history exist."""
    s = s.dropna()
    md = s.index.strftime("%m-%d").where(~((s.index.month == 2) & (s.index.day == 29)), "02-28")
    mat = pd.DataFrame({"y": s.index.year, "md": md, "v": s.values}).pivot_table(index="md", columns="y", values="v")
    grid = mat.index.tolist()
    n = len(grid)
    sm = pd.concat([mat.iloc[(np.arange(n) + k) % n].reset_index(drop=True) for k in range(-half_window, half_window + 1)]
                   ).groupby(level=0).mean()
    sm.index = grid
    out = pd.Series(np.nan, index=s.index)
    for y in sorted(set(s.index.year)):
        prev = [c for c in sm.columns if y - years_back <= c < y]
        if len(prev) >= min_years:
            sel = s.index.year == y
            out[sel] = sm[prev].mean(axis=1).reindex(md[sel]).values
    return out


def weather_demand_anomaly(hdd: pd.Series, cdd: pd.Series, k_cdd: float = 1.0) -> pd.Series:
    """Daily degree-day anomaly (bullish for gas when positive): HDD anomaly in Nov-Mar, CDD anomaly in Jun-Aug
    (power burn), zero in the shoulder months where weather barely moves gas demand."""
    ah = hdd - causal_normals(hdd)
    ac = cdd - causal_normals(cdd)
    m = hdd.index.month
    out = pd.Series(0.0, index=hdd.index)
    out[np.isin(m, WINTER)] = ah[np.isin(m, WINTER)]
    out[np.isin(m, SUMMER)] = k_cdd * ac[np.isin(m, SUMMER)]
    out[ah.isna()] = np.nan
    return out


def expanding_z(x: pd.Series, min_periods: int = 250) -> pd.Series:
    """x divided by its expanding std of strictly earlier values (no look-ahead)."""
    sd = x.expanding(min_periods).std().shift(1)
    return x / sd


# ---------- storage ----------
def weekly_weather(hdd: pd.Series, cdd: pd.Series, storage_dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Degree days summed over each EIA storage week (Saturday to Friday, labelled by the Friday)."""
    h = hdd.rolling(7).sum().reindex(storage_dates)
    c = cdd.rolling(7).sum().reindex(storage_dates)
    return pd.DataFrame({"hdd": h, "cdd": c})


def storage_expected(storage: pd.Series, hdd: pd.Series, cdd: pd.Series, min_weeks: int = 260) -> pd.DataFrame:
    """Weather-model expectation of each week's net storage change, refitted on an expanding window.

    change_w = seasonal harmonics (2 pairs) + b_h * HDD_w + b_c * CDD_w + b_l * (storage_level - 5y same-week average)
    The fit for week w only uses weeks before w. `surprise` = actual - expected (Bcf).
    This is NOT the analyst consensus (not free); it is a mechanical weather-adjusted expectation."""
    chg = storage.diff()
    ww = weekly_weather(hdd, cdd, storage.index)
    doy = storage.index.dayofyear.values
    ang = 2 * np.pi * doy / 365.25
    X = pd.DataFrame({"c1": np.cos(ang), "s1": np.sin(ang), "c2": np.cos(2 * ang), "s2": np.sin(2 * ang),
                      "hdd": ww["hdd"].values, "cdd": ww["cdd"].values}, index=storage.index)
    X["const"] = 1.0
    fiveyr = five_year_avg(storage)
    X["dev"] = (storage.shift(1) - fiveyr.shift(1)) / 100.0
    d = pd.concat([chg.rename("y"), X], axis=1).dropna()
    exp = pd.Series(np.nan, index=storage.index)
    cols = [c for c in X.columns]
    idx = d.index
    for i in range(min_weeks, len(idx)):
        tr = d.iloc[:i]
        beta, *_ = np.linalg.lstsq(tr[cols].values, tr["y"].values, rcond=None)
        exp[idx[i]] = float(d.iloc[i][cols].values @ beta)
    out = pd.DataFrame({"actual": chg, "expected": exp})
    out["surprise"] = out["actual"] - out["expected"]
    return out


def five_year_avg(storage: pd.Series) -> pd.Series:
    """Average storage level for the same week of the previous five years (52-week steps, so the calendar
    drifts by at most a few days; needs at least 3 of the 5). Uses only earlier weeks."""
    lags = pd.concat([storage.shift(52 * k).rename(k) for k in range(1, 6)], axis=1)
    return lags.mean(axis=1).where(lags.notna().sum(axis=1) >= 3)


def release_date(friday: pd.Timestamp) -> pd.Timestamp:
    """EIA publishes the week ending Friday on the following Thursday (holiday weeks shift; ignored)."""
    return friday + pd.Timedelta(days=6)


# ---------- evaluation ----------
def fwd_return(px: pd.Series, entry_lag: int, h: int) -> pd.Series:
    """Return from close(t+entry_lag) to close(t+entry_lag+h), indexed by signal date t, on px's own trading days."""
    return px.shift(-(entry_lag + h)) / px.shift(-entry_lag) - 1


def newey_west_t(y: np.ndarray, lag: int) -> float:
    """t-stat of the mean of y with Newey-West (Bartlett) standard errors."""
    y = np.asarray(y, float)
    y = y[~np.isnan(y)]
    n = len(y)
    if n < 10:
        return float("nan")
    e = y - y.mean()
    lrv = e @ e / n
    for k in range(1, min(lag, n - 1) + 1):
        lrv += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(y.mean() / np.sqrt(max(lrv, 1e-18) / n))


def slope_t(sig: pd.Series, ret: pd.Series, lag: int) -> dict:
    """OLS slope of forward return on the (standardised) signal with Newey-West t on the slope.
    Robust to the instrument's constant drift (roll decay lives in the intercept)."""
    d = pd.concat([sig.rename("x"), ret.rename("y")], axis=1).dropna()
    if len(d) < 30 or d["x"].std() == 0:
        return {"n": len(d), "slope": np.nan, "t": np.nan, "ic": np.nan}
    x = d["x"].values - d["x"].mean()
    y = d["y"].values
    b = (x @ (y - y.mean())) / (x @ x)
    resid = (y - y.mean()) - b * x
    u = x * resid
    n = len(d)
    s = u @ u / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (u[k:] @ u[:-k]) / n
    se = np.sqrt(s / n) / (x @ x / n) 
    ic = float(d["x"].rank().corr(d["y"].rank()))
    return {"n": n, "slope": float(b), "t": float(b / se) if se > 0 else np.nan, "ic": ic}


def staggered_pnl(sig: pd.Series, px: pd.Series, h: int, entry_lag: int = 1, cost_round_trip: float = 0.0,
                  long_only: bool = False, demean_instrument: bool = False) -> pd.DataFrame:
    """Daily P&L of a signal in {-1,0,+1} held h trading days from the close `entry_lag` days after the signal.
    A cohort is opened each day, so positions average over h cohorts (1/h of capital each).
    Costs: |change in position| * cost_round_trip / 2 per day. `demean_instrument` removes the instrument's
    own average daily return so structural roll decay is not credited to (or charged against) the signal."""
    r = px.pct_change()
    if demean_instrument:
        r = r - r.mean()
    s = sig.reindex(px.index).fillna(0.0)
    if long_only:
        s = s.clip(lower=0)
    pos = s.shift(entry_lag).rolling(h, min_periods=1).sum().shift(0) / h
    # pos[t] = average of cohorts opened at closes <= t; it earns the return from t to t+1
    gross = pos.shift(1) * r      # position set at close t-1 earns r[t]
    turn = pos.diff().abs().fillna(0) 
    cost = turn.shift(1).fillna(0) * cost_round_trip / 2
    return pd.DataFrame({"gross": gross, "cost": cost, "net": gross - cost, "pos": pos.shift(1)}).dropna(subset=["gross"])


def summarise(pnl: pd.DataFrame, split: str | None = None) -> dict:
    """Annualised stats on daily net P&L (zero when flat is included) and a full-sample NW t-stat."""
    def stats(x: pd.Series) -> dict:
        if len(x) < 30:
            return {"ann": np.nan, "sharpe": np.nan, "t": np.nan}
        return {"ann": float(x.mean() * 252), "sharpe": float(x.mean() / x.std() * np.sqrt(252)) if x.std() > 0 else np.nan,
                "t": newey_west_t(x.values, 10)}
    out = {"days_in_market": float((pnl["pos"].abs() > 1e-9).mean())}
    out["all"] = stats(pnl["net"])
    out["gross_ann"] = float(pnl["gross"].mean() * 252)
    out["cost_ann"] = float(pnl["cost"].mean() * 252)
    if split:
        out["is"] = stats(pnl.loc[:split, "net"])
        out["oos"] = stats(pnl.loc[split:, "net"])
    return out
