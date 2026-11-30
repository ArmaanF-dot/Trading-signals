"""Batch 8: UK and European public data (Contracts Finder awards, Land Registry sales, German power, UK storms).

Rules fixed in advance, entry at the first close after the information was public, strict date split, pass bar
in-sample t > 1.5 and hold-out t > 2. Event studies are measured against the stock's own average excess return
(and, for 1a, against a basket of peers) and get a same-season random-date placebo; signal studies get a
circular-shift placebo. Costs at 0.05% (spread bet / futures-like) and 2.5% round trip per leg."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H

C = core.C
FUT, RET = H.FUT, H.RET


def _px(sym):
    try:
        return H.px(sym)
    except FileNotFoundError:
        return None


def ex_series(t: pd.Series, bench: pd.Series | None, h: int) -> pd.Series:
    r = core.fwd_ret(t, h)
    if bench is not None:
        r = r - core.fwd_ret(bench.reindex(t.index).ffill(), h)
    return r


def pooled(name: str, ev: pd.DataFrame, bench_name: str | dict, split: str, horizons=(5, 20), sign: int = 1,
           min_gap: int = 10, placebo: bool = True, n_perm: int = 2000) -> list[dict]:
    """ev: columns date, ticker. Each event: first close after date; excess return vs bench, demeaned by the stock's
    own average excess over the same horizon. Events within `min_gap` days for one ticker are merged. The t-stat is
    clustered by month. p_placebo: random date within +-30 days of each event for the same stock."""
    rows = []
    ev = ev.sort_values("date")
    kept = []
    last = {}
    for r in ev.itertuples():
        if r.ticker in last and (r.date - last[r.ticker]).days <= min_gap:
            continue
        last[r.ticker] = r.date
        kept.append((r.ticker, r.date))
    ev = pd.DataFrame(kept, columns=["ticker", "date"])
    for h in horizons:
        parts, pools = [], []
        for tic, g in ev.groupby("ticker"):
            t = _px(tic)
            if t is None or len(t) < 300:
                continue
            b = bench_name[tic] if isinstance(bench_name, dict) else _px(bench_name)
            b = _px(b) if isinstance(b, str) else b
            ex = ex_series(t, b, h).dropna()
            if ex.empty:
                continue
            ent = H.entry_dates(pd.DatetimeIndex(g["date"]), t.index)
            v = sign * (ex.reindex(ent).values - ex.mean())
            parts.append(pd.DataFrame({"date": g["date"].values, "ex": v, "tic": tic}))
            for e in ent:
                if pd.notna(e):
                    pool = ex[(ex.index >= e - pd.Timedelta(days=30)) & (ex.index <= e + pd.Timedelta(days=30))]
                    if len(pool):
                        pools.append((e, pool.values, ex.mean()))
        if not parts:
            continue
        d = pd.concat(parts).dropna()
        for per, m in (("in-sample", d["date"] < pd.Timestamp(split)), ("hold-out", d["date"] >= pd.Timestamp(split))):
            x = d[m]
            n = len(x)
            mon = x.groupby(pd.to_datetime(x["date"]).dt.to_period("M"))["ex"].mean()
            t = mon.mean() / (mon.std() / np.sqrt(len(mon))) if len(mon) > 4 and mon.std() > 0 else np.nan
            p = np.nan
            if placebo and per == "hold-out" and n >= 8:
                sel = [(pl, mu) for e, pl, mu in pools if e >= pd.Timestamp(split)]
                if sel:
                    rng = np.random.default_rng(1)
                    null = np.array([sign * np.mean([q[rng.integers(len(q))] - mu for q, mu in sel]) for _ in range(n_perm)])
                    p = float((null >= x["ex"].mean()).mean())
            rows.append({"idea": name, "h": h, "period": per, "n": n, "IC": np.nan, "t": t, "n_top": n,
                         "top_ex_pct": x["ex"].mean() * 100 if n else np.nan,
                         "median_pct": x["ex"].median() * 100 if n else np.nan,
                         "top_net_fut_pct": (x["ex"].mean() - 4 * FUT) * 100 if n else np.nan,
                         "top_net_retail_pct": (x["ex"].mean() - 4 * RET) * 100 if n else np.nan,
                         "p_placebo": p})
    return rows


def with_signal_placebo(rows: list[dict], sig: pd.Series, target, bench, split, sign, horizons, n_perm=2000) -> list[dict]:
    """Circular-shift placebo for hold-out rows of a signal study: p = share of shifted signals with IC >= real."""
    sig = sig.dropna()
    ent = H.entry_dates(sig.index, target.index)
    for h in horizons:
        ex = H.fwd_excess(target, bench, ent, h)
        d = pd.DataFrame({"s": sig.values * sign, "ex": ex, "date": sig.index}).dropna()
        d = d[d["date"] >= pd.Timestamp(split)]
        if len(d) < 20:
            continue
        real = d["s"].rank().corr(d["ex"].rank())
        rng = np.random.default_rng(2)
        s = d["s"].values
        null = []
        for _ in range(n_perm):
            k = int(rng.integers(8, len(s) - 8))
            null.append(pd.Series(np.roll(s, k)).rank().corr(d["ex"].rank().reset_index(drop=True)))
        p = float((np.array(null) >= real).mean())
        for r in rows:
            if r["h"] == h and r["period"] == "hold-out":
                r["p_placebo"] = p
    return rows


def basket_of(syms: list[str]):
    have = [s for s in syms if _px(s) is not None]
    return H.basket(have) if have else None, have


def signal_idea(name, sig, target, bench, split, horizons, step_days, sign=1):
    rows = H.eval_signal(name, sig, target, bench, split, horizons, step_days, sign)
    return with_signal_placebo(rows, sig, target, bench, split, sign, horizons)


# ---------- 1. Contracts Finder: big government awards to listed suppliers ----------
def awards() -> pd.DataFrame:
    a = pd.read_csv(C / "cf_awards_listed.csv")
    a["date"] = pd.to_datetime(a["published"], utc=True, errors="coerce").dt.tz_localize(None).dt.normalize()
    a = a.dropna(subset=["date"])
    a["value"] = pd.to_numeric(a["value"], errors="coerce")
    return a


def contracts() -> list[dict]:
    a = awards()
    a = a[a["date"] >= "2016-01-01"]
    split = "2022-01-01"
    big = a[a["value"] >= 10e6]
    rows = pooled("1a Award notice >= GBP 10m to a listed supplier -> stock vs FTSE 100 (long)", big, "^FTSE", split)
    rows += pooled("1b ...award >= GBP 50m", a[a["value"] >= 50e6], "^FTSE", split)
    mod = big[big["buyer"].fillna("").str.contains("Defence|Ministry of Defence", case=False)]
    rows += pooled("1c ...buyer is the MoD", mod, "^FTSE", split)
    # first >= GBP 10m award to that supplier in 12 months (surprise) and a cluster of 3+ awards of any size in 30 days
    big = big.sort_values("date")
    prev = big.groupby("ticker")["date"].shift(1)
    first = big[prev.isna() | ((big["date"] - prev).dt.days > 365)]
    rows += pooled("1d ...first >= GBP 10m award to that supplier in 12 months", first, "^FTSE", split)
    cl = []
    for tic, g in a.groupby("ticker"):
        d = g["date"].sort_values().reset_index(drop=True)
        for i in range(2, len(d)):
            if (d[i] - d[i - 2]).days <= 30:
                cl.append({"ticker": tic, "date": d[i]})
    rows += pooled("1e ...3+ award notices (any size) in 30 days", pd.DataFrame(cl), "^FTSE", split, min_gap=30)
    # peer-basket benchmark: other listed suppliers, same dates
    tics = sorted(big["ticker"].unique())
    peers = {}
    for tic in tics:
        pb, _ = basket_of([t for t in tics if t != tic])
        if pb is not None:
            peers[tic] = pb
    rows += pooled("1f ...award >= GBP 10m, vs basket of the other listed suppliers", big, peers, split)
    return rows


# ---------- 2. Land Registry sales as an early read on housing turnover ----------
def housing() -> list[dict]:
    p = pd.read_csv(C / "pricepaid_monthly.csv")
    p["m"] = pd.PeriodIndex(p["month"], freq="M")
    p = p.set_index("m").sort_index()
    p = p[p.index < pd.Period(pd.Timestamp.today(), "M") - 2]  # drop the incomplete recent months
    s3 = p["sales"].rolling(3).sum()
    yoy = np.log(s3 / s3.shift(12))
    avail = lambda s: pd.Series(s.values, index=s.index.to_timestamp("M") + pd.Timedelta(days=75))  # registration lag
    hb, _ = basket_of(["PSN.L", "BKG.L", "TW.L", "CRST.L", "BTRW.L", "BWY.L", "VTY.L"])
    mid = _px("^FTMC")
    split = "2016-01-01"
    sig = avail(yoy.dropna())
    rows = signal_idea("2a UK home sales (3m, year on year) rising -> housebuilders vs FTSE 250", sig, hb, mid, split, (20, 60), 21)
    top = (p["million_plus"] / p["sales"]).rolling(3).mean()
    top_chg = (top - top.shift(12)).dropna()
    pr, _ = basket_of(["FOXT.L", "SVS.L", "LRE.L", "BKG.L"])
    rows += signal_idea("2b Share of GBP 1m+ sales rising -> prime London names (Foxtons, Savills, Berkeley) vs FTSE 250",
                        avail(top_chg), pr, mid, split, (20, 60), 21)
    nb = (p["newbuild"] / p["sales"]).rolling(3).mean()
    comb = (yoy - yoy.rolling(60, min_periods=24).mean()) / yoy.rolling(60, min_periods=24).std() \
        + (nb - nb.shift(12) - (nb - nb.shift(12)).rolling(60, min_periods=24).mean()) / (nb - nb.shift(12)).rolling(60, min_periods=24).std()
    rows += signal_idea("2c ...sales growth + new-build share rising together (combined z) -> housebuilders vs FTSE 250",
                        avail(comb.dropna()), hb, mid, split, (20, 60), 21)
    return rows


# ---------- 3. German power: renewables drought and price spikes -> utilities ----------
def smard_daily() -> pd.DataFrame:
    s = pd.read_csv(C / "smard_hourly.csv.gz", index_col=0, parse_dates=True)
    d = s.resample("D").agg({"wind_on": "sum", "wind_off": "sum", "solar": "sum", "load": "sum", "price": "mean"})
    d["ren"] = d[["wind_on", "wind_off", "solar"]].sum(axis=1)
    d["wind"] = d[["wind_on", "wind_off"]].sum(axis=1)
    return d[d["load"] > 0]


def power() -> list[dict]:
    d = smard_daily()
    w = d.resample("W-SUN").agg({"ren": "sum", "wind": "sum", "solar": "sum", "load": "sum", "price": "mean"})
    w = w[w["load"] > 0].iloc[1:-1]
    key = pd.Series(np.minimum(w.index.isocalendar().week.to_numpy().astype(int), 52), index=w.index)
    ren_anom = H.anomaly_same_period(w["ren"] / w["load"], key, years=5, min_years=2)
    price_z = (np.log(w["price"].clip(lower=1)) - np.log(w["price"].clip(lower=1)).shift(1).rolling(26).mean())
    util, _ = basket_of(["RWE.DE", "EOAN.DE"])
    dax = _px("^GDAXI")
    split = "2021-01-01"
    sig = ren_anom.dropna()
    sig.index = sig.index + pd.Timedelta(hours=12)
    rows = signal_idea("3a German wind+solar share of load vs same week in past years (low = Dunkelflaute) -> RWE/E.ON vs DAX (long when low)",
                       sig, util, dax, split, (5, 20), 5, sign=-1)
    pz = price_z.dropna()
    pz.index = pz.index + pd.Timedelta(hours=12)
    rows += signal_idea("3b German day-ahead power price jump vs past 26 weeks -> RWE/E.ON vs DAX", pz, util, dax, split, (5, 20), 5)
    both = (-(ren_anom - ren_anom.expanding(26).mean()) / ren_anom.expanding(26).std() + (price_z - price_z.expanding(26).mean()) / price_z.expanding(26).std()).dropna()
    both.index = both.index + pd.Timedelta(hours=12)
    rows += signal_idea("3c ...Dunkelflaute and price jump together (combined z) -> RWE/E.ON vs DAX", both, util, dax, split, (5, 20), 5)
    # monthly wind anomaly -> offshore wind developer / turbine maker
    m = d["wind"].resample("ME").sum()
    mk = pd.Series(m.index.month, index=m.index)
    wa = H.anomaly_same_period(np.log(m), mk, years=5, min_years=2).dropna()
    wa.index = wa.index + pd.Timedelta(days=2)
    wind_eq, _ = basket_of(["ORSTED.CO", "VWS.CO"])
    stoxx = _px("^STOXX50E")
    if wind_eq is not None and stoxx is not None:
        rows += signal_idea("3d German monthly wind output vs same month in past years -> Orsted/Vestas vs Euro Stoxx 50",
                            wa, wind_eq, stoxx, split, (10, 20), 21)
    return rows


# ---------- 4. UK storms -> home and motor insurers ----------
def storms() -> pd.DataFrame:
    w = pd.read_csv(C / "uk_storm_daily.csv", parse_dates=["d"])
    w["v"] = w["ws"]  # sustained hourly max; gust reports are too patchy
    w = w[w["d"].dt.month.isin([10, 11, 12, 1, 2, 3])]
    w["thr"] = w.groupby("station")["v"].transform(lambda s: s.quantile(0.97))
    w["hit"] = w["v"] >= w["thr"]
    g = w.groupby("d").agg(n=("hit", "sum"), st=("station", "nunique"))
    return g[(g["n"] >= 3)].reset_index()


def uk_storms() -> list[dict]:
    g = storms()
    ev = g["d"].sort_values().reset_index(drop=True)
    ins = [s for s in ["ADM.L", "AV.L", "HSX.L", "LGEN.L", "DLG.L", "RSA.L"] if _px(s) is not None]
    ev1 = pd.DataFrame({"date": ev})
    split = "2016-01-01"
    rows = []
    parts = []
    for t in ins:
        parts.append(ev1.assign(ticker=t))
    allv = pd.concat(parts)
    rows += pooled("4a Storm day (>=3 of 5 UK airports above their own 97th percentile wind, Oct-Mar) -> UK insurers vs FTSE 100 (short)",
                   allv, "^FTSE", split, sign=-1, min_gap=3)
    # back-to-back: another storm day within the previous 14 days
    b2b = [d for i, d in enumerate(ev) if i > 0 and 3 < (d - ev[i - 1]).days <= 14]
    parts = [pd.DataFrame({"date": b2b}).assign(ticker=t) for t in ins]
    rows += pooled("4b ...second storm within 14 days of the last (claims pile up)", pd.concat(parts), "^FTSE", split, sign=-1, min_gap=3)
    # severe: >=4 airports above their threshold
    sev = g[g["n"] >= 5]["d"]
    parts = [pd.DataFrame({"date": sev}).assign(ticker=t) for t in ins]
    rows += pooled("4c ...severe storm (>=5 airports above their 97th percentile)", pd.concat(parts), "^FTSE", split, sign=-1, min_gap=3)
    return rows


IDEAS = [contracts, housing, power, uk_storms]


def run_all() -> pd.DataFrame:
    rows = []
    for f in IDEAS:
        try:
            rows += f()
        except FileNotFoundError as e:
            print("skip", f.__name__, e)
    return pd.DataFrame(rows)
