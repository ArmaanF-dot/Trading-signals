"""Forecast-revision and forecast-anomaly signals from archived GFS leads.

`lead_k` frames are indexed by *target* date (column k = forecast issued k days earlier).
At signal date t, the forecast for day t+k at lead k was issued during day t, and the lead k+1 forecast
for that same day was issued during day t-1, so both are known by the close of t. The one-day
delay before entry is applied by the caller (entry_lag >= 1), not here.
"""
import numpy as np
import pandas as pd

from edge.energy import core


def _full(df: pd.DataFrame) -> pd.DataFrame:
    return df.reindex(pd.date_range(df.index.min(), df.index.max(), freq="D"))


def revision(dd: pd.DataFrame, horizon: int = 6) -> pd.Series:
    """Day-over-day change in the total forecast degree days for the next `horizon` days, in degree days:
    sum_{k=1..horizon} [ lead_k(t+k) - lead_{k+1}(t+k) ]. Positive = forecast got colder (HDD) or hotter (CDD)."""
    d = _full(dd)
    parts = []
    for k in range(1, horizon + 1):
        new = d[f"lead{k}"].shift(-k)
        old = d[f"lead{k + 1}"].shift(-k)
        parts.append(new - old)
    return pd.concat(parts, axis=1).sum(axis=1, min_count=horizon)


def forecast_total(dd: pd.DataFrame, horizon: int = 7) -> pd.Series:
    """Sum of the freshest forecast degree days for t+1..t+horizon (lead k for day t+k)."""
    d = _full(dd)
    parts = [d[f"lead{k}"].shift(-k) for k in range(1, horizon + 1)]
    return pd.concat(parts, axis=1).sum(axis=1, min_count=horizon)


def calibrated_anomaly(model_total: pd.Series, actual_dd: pd.Series, normals: pd.Series, horizon: int = 7,
                       min_days: int = 365) -> pd.Series:
    """Forecast anomaly vs causal normals, after mapping the 14-city model scale onto the CPC series.

    The mapping a + b*model is an expanding OLS of realised CPC degree days (same date) on the model's
    lead-1 total over days *before* t - so nothing is fitted on the future. Here model_total is the
    horizon-day forecast sum and actual is summed the same way over the same target days."""
    act = pd.concat([actual_dd.shift(-k) for k in range(1, horizon + 1)], axis=1).sum(axis=1, min_count=horizon)
    nrm = pd.concat([normals.shift(-k) for k in range(1, horizon + 1)], axis=1).sum(axis=1, min_count=horizon)
    d = pd.concat([model_total.rename("m"), act.rename("a")], axis=1).dropna()
    out = pd.Series(np.nan, index=model_total.index)
    # a window of targets is only fully known `horizon` days after t, so fit on rows <= t - horizon
    for t in model_total.dropna().index:
        tr = d.loc[: t - pd.Timedelta(days=horizon)]
        if len(tr) < min_days:
            continue
        x, y = tr["m"].values, tr["a"].values
        b = ((x - x.mean()) @ (y - y.mean())) / ((x - x.mean()) @ (x - x.mean()))
        a = y.mean() - b * x.mean()
        out[t] = a + b * model_total[t] - nrm.get(t, np.nan)
    return out
