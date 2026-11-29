"""Shared test harness for the second batch: every idea reduces to either a signal series (value known on its
index date) or a list of event dates, tested against a target's forward excess return with a strict date split.

Costs: "futures" = 0.05% per side per leg, "retail" = 2.5% round trip per leg (1.25% per side).
"""
import numpy as np
import pandas as pd

from edge.wacky import core

FUT, RET = 0.0005, 0.0125


def px(sym: str) -> pd.Series:
    p = core.C / f"px_{sym.replace('^', '_').replace('=', '_')}.csv"
    return pd.read_csv(p, index_col=0, parse_dates=True)["adj"].astype(float).dropna()


def basket(syms: list[str]) -> pd.Series:
    r = pd.DataFrame({s: px(s).pct_change() for s in syms})
    r = r[r.notna().any(axis=1)]
    return (1 + r.mean(axis=1, skipna=True).fillna(0)).cumprod()


def entry_dates(known: pd.DatetimeIndex, trading: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """First trading day strictly after each known date (NaT if beyond data or more than 7 days later,
    e.g. before the price history starts)."""
    known = pd.DatetimeIndex(known)
    k = trading.searchsorted(known + pd.Timedelta(hours=12))
    return pd.DatetimeIndex([trading[i] if i < len(trading) and (trading[i] - kd).days <= 7 else pd.NaT
                             for i, kd in zip(k, known)])


def fwd_excess(target: pd.Series, bench: pd.Series | None, entries, h: int) -> np.ndarray:
    t = target.copy()
    a = core.fwd_ret(t, h)
    if bench is not None:
        b = core.fwd_ret(bench.reindex(t.index).ffill(), h)
        a = a - b
    return a.reindex(entries).values


def eval_signal(name: str, sig: pd.Series, target: pd.Series, bench: pd.Series | None, split: str,
                horizons=(5, 20), step_days: int = 5, sign: int = 1, groups: pd.Series | None = None) -> list[dict]:
    """sig: value known at its index date (may repeat dates if `groups` labels a panel). sign: +1 if a high
    signal should predict a high excess return, -1 if low. Returns IS/OOS rows."""
    sig = sig.dropna()
    legs = 1 if bench is None else 2
    ent = entry_dates(sig.index, target.index)
    rows = []
    for h in horizons:
        ex = fwd_excess(target, bench, ent, h) if not isinstance(target, dict) else None
        d = pd.DataFrame({"s": sig.values * sign, "ex": ex, "date": sig.index}).dropna()
        rows += _rows(name, d, split, h, step_days, legs)
    return rows


def eval_panel(name: str, panel: pd.DataFrame, targets: dict, bench: pd.Series | None, split: str,
               horizons=(5, 20), step_days: int = 5, sign: int = 1) -> list[dict]:
    """panel: columns date, key, s. targets: key -> price series."""
    legs = 1 if bench is None else 2
    rows = []
    for h in horizons:
        parts = []
        for k, g in panel.groupby("key"):
            if k not in targets:
                continue
            t = targets[k]
            ent = entry_dates(pd.DatetimeIndex(g["date"]), t.index)
            parts.append(pd.DataFrame({"s": g["s"].values * sign, "ex": fwd_excess(t, bench, ent, h), "date": g["date"].values}))
        d = pd.concat(parts).dropna()
        # demean the signal within each date so the test is cross-sectional plus time-series pooled
        rows += _rows(name, d, split, h, step_days, legs)
    return rows


def _rows(name, d, split, h, step_days, legs):
    out = []
    ins = d["date"] < pd.Timestamp(split)
    thr = d.loc[ins, "s"].quantile(2 / 3) if ins.sum() > 10 else np.nan
    for per, m in (("in-sample", ins), ("hold-out", ~ins)):
        x = d[m]
        if len(x) < 8:
            out.append({"idea": name, "h": h, "period": per, "n": len(x)})
            continue
        ic = x["s"].rank().corr(x["ex"].rank())
        lags = max(1, int(np.ceil(h / step_days)))
        t = core.nw_t(np.sign(x["s"] - x.loc[:, "s"].median()) * x["ex"], lags) if len(x) > 10 else np.nan
        top = x[x["s"] > thr]["ex"]
        out.append({"idea": name, "h": h, "period": per, "n": len(x), "IC": ic, "t": t, "n_top": len(top),
                    "top_ex_pct": top.mean() * 100, "all_ex_pct": x["ex"].mean() * 100,
                    "top_net_fut_pct": (top.mean() - 2 * FUT * legs) * 100,
                    "top_net_retail_pct": (top.mean() - 2 * RET * legs) * 100})
    return out


def eval_events(name: str, dates, target: pd.Series, bench: pd.Series | None, split: str, horizons=(5, 20),
                sign: int = 1, min_gap_days: int = 10) -> list[dict]:
    """Event study: mean signed excess return after each event vs the target's average excess over the same horizon.
    Events closer than `min_gap_days` to the previous kept event are merged (first one kept)."""
    legs = 1 if bench is None else 2
    kept = []
    for d in sorted(set(pd.DatetimeIndex(dates).normalize())):
        if not kept or (d - kept[-1]).days > min_gap_days:
            kept.append(d)
    dates = pd.DatetimeIndex(kept)
    ent = entry_dates(dates, target.index)
    out = []
    for h in horizons:
        base_all = core.fwd_ret(target, h)
        if bench is not None:
            base_all = base_all - core.fwd_ret(bench.reindex(target.index).ffill(), h)
        ex = sign * (base_all.reindex(ent).values - base_all.mean())
        d = pd.DataFrame({"ex": ex, "date": dates}).dropna()
        for per, m in (("in-sample", d["date"] < pd.Timestamp(split)), ("hold-out", d["date"] >= pd.Timestamp(split))):
            x = d.loc[m, "ex"]
            n = len(x)
            out.append({"idea": name, "h": h, "period": per, "n": n, "IC": np.nan,
                        "t": x.mean() / (x.std() / np.sqrt(n)) if n > 2 and x.std() > 0 else np.nan, "n_top": n,
                        "top_ex_pct": x.mean() * 100 if n else np.nan, "all_ex_pct": np.nan,
                        "top_net_fut_pct": (x.mean() - 2 * FUT * legs) * 100 if n else np.nan,
                        "top_net_retail_pct": (x.mean() - 2 * RET * legs) * 100 if n else np.nan})
    return out


def anomaly_same_period(s: pd.Series, key: pd.Series, years: int = 10, min_years: int = 3, log: bool = False) -> pd.Series:
    """Value minus the mean of the same `key` (e.g. week-of-year or month) over the previous `years` years.
    s and key share an index of period-end dates. Causal."""
    v = np.log1p(s) if log else s
    df = pd.DataFrame({"v": v, "k": key.values, "y": s.index.year}, index=s.index)
    out = pd.Series(np.nan, index=s.index)
    for k, g in df.groupby("k"):
        for i, (idx, r) in enumerate(g.iterrows()):
            prev = g[(g["y"] < r["y"]) & (g["y"] >= r["y"] - years)]["v"].dropna()
            if len(prev) >= min_years:
                out[idx] = r["v"] - prev.mean()
    return out


def zscore_is(s: pd.Series, split: str) -> pd.Series:
    ins = s[s.index < pd.Timestamp(split)]
    return (s - ins.mean()) / ins.std()


def placebo_same_season(name: str, dates, target: pd.Series, bench: pd.Series | None, h: int, sign: int = 1,
                        window: int = 30, n_perm: int = 3000, seed: int = 0, min_gap_days: int = 10) -> dict:
    """Random-date check for an event study: for each event draw a random trading day within +-`window` days of it
    (same year and season) and recompute the mean signed excess return. p = share of draws >= the real mean."""
    kept = []
    for d in sorted(set(pd.DatetimeIndex(dates).normalize())):
        if not kept or (d - kept[-1]).days > min_gap_days:
            kept.append(d)
    r = core.fwd_ret(target, h)
    if bench is not None:
        r = r - core.fwd_ret(bench.reindex(target.index).ffill(), h)
    r = r.dropna()
    ent = entry_dates(pd.DatetimeIndex(kept), target.index)
    real_vals = [r.get(e, np.nan) for e in ent if pd.notna(e)]
    real = sign * np.nanmean(real_vals) if real_vals else np.nan
    pools = []
    for e in ent:
        if pd.isna(e):
            continue
        pool = r[(r.index >= e - pd.Timedelta(days=window)) & (r.index <= e + pd.Timedelta(days=window))]
        if len(pool):
            pools.append(pool.values)
    if not pools:
        return {"idea": name, "h": h, "n": 0}
    rng = np.random.default_rng(seed)
    null = np.array([sign * np.mean([p[rng.integers(len(p))] for p in pools]) for _ in range(n_perm)])
    return {"idea": name, "h": h, "n": len(pools), "real_pct": real * 100, "placebo_pct": null.mean() * 100,
            "p": float((null >= real).mean())}
