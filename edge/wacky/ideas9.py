"""Batch 9: the wackiest end, internet / culture / behavioural data (Wikipedia attention, npm downloads, bookmaker-friendly
weekends, Super Bowl indicator, lunar-calendar festivals, Friday 13th, crypto on-chain + Fear & Greed, box office, Billboard
title mood, plus a Powerball calibration placebo).

Signals are fixed in advance and only use what was public on the signal date; entry is the first close strictly after it.
Pass bar as before: in-sample t > 1.5 and hold-out t > 2. Every time-series idea also gets a circular-shift placebo
(the signal shifted by a random lag of at least a year, 1000 draws) and every event idea a same-season random-date
placebo; panel ideas get a within-week permutation placebo."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H

C = core.C
FUT, RET = H.FUT, H.RET
PLACEBOS: list[dict] = []


def _tp(name, sig, target, bench, split, h, step, sign, n=1000, seed=1):
    """Circular-shift placebo for a time-series signal: share of shifted signals whose hold-out t >= the real one."""
    sig = sig.dropna()
    ent = H.entry_dates(sig.index, target.index)
    ex = H.fwd_excess(target, bench, ent, h)
    base = pd.DataFrame({"s": sig.values * sign, "ex": ex, "date": sig.index}).dropna().reset_index(drop=True)
    if len(base) < 60:
        return
    real = H._rows(name, base, split, h, step, 1)[1].get("t", np.nan)
    if not np.isfinite(real):
        return
    rng = np.random.default_rng(seed)
    gap = max(52, len(base) // 20)
    ts = []
    for _ in range(n):
        k = int(rng.integers(gap, len(base) - gap))
        d = base.copy()
        d["s"] = np.roll(base["s"].values, k)
        ts.append(H._rows(name, d, split, h, step, 1)[1].get("t", np.nan))
    ts = np.array(ts, dtype=float)
    PLACEBOS.append({"idea": name, "h": h, "hold-out t": real, "placebo mean t": np.nanmean(ts),
                     "p (placebo t >= real)": float(np.nanmean(ts >= real))})


def ts_test(name, sig, target, bench, split, horizons, step, sign=1, placebo=True):
    rows = H.eval_signal(name, sig, target, bench, split, horizons, step_days=step, sign=sign)
    if placebo:
        for h in horizons:
            _tp(name, sig, target, bench, split, h, step, sign)
    return rows


def rel(a: str, b: str) -> pd.Series:
    pa, pb = H.px(a), H.px(b)
    return (pa / pb.reindex(pa.index).ffill()).dropna()


def panel_test(name, panel, targets, bench, split, horizons=(5, 20), sign=1, n_perm=300, seed=2) -> list[dict]:
    """panel: date (known), key, s. Each week the top third of s (or s>0 when most values are zero) minus the bottom
    third (or s==0), signed; weekly spread series -> Newey-West t. Costs: two legs (long and short), 0.05% / 1.25% a side."""
    rng = np.random.default_rng(seed)
    out = []
    for h in horizons:
        parts = []
        for k, g in panel.groupby("key"):
            t = targets.get(k)
            if t is None or len(t) < 300:
                continue
            ent = H.entry_dates(pd.DatetimeIndex(g["date"]), t.index)
            parts.append(pd.DataFrame({"date": g["date"].values, "key": k, "s": g["s"].values,
                                       "ex": H.fwd_excess(t, bench, ent, h)}))
        d = pd.concat(parts).dropna()
        d["date"] = pd.to_datetime(d["date"])

        def spreads(df):
            res = {}
            for dt, g in df.groupby("date"):
                if len(g) < 6:
                    continue
                if (g["s"] == 0).mean() > 1 / 3:
                    hi, lo = g[g["s"] > 0], g[g["s"] == 0]
                else:
                    q1, q2 = g["s"].quantile([1 / 3, 2 / 3])
                    hi, lo = g[g["s"] >= q2], g[g["s"] <= q1]
                if len(hi) and len(lo):
                    res[dt] = sign * (hi["ex"].mean() - lo["ex"].mean())
            return pd.Series(res).sort_index()

        sp = spreads(d)
        if sp.empty:
            print('empty spreads', name, h, len(d))
            continue
        lags = max(1, int(np.ceil(h / 5)))
        real_t = np.nan
        for per, m in (("in-sample", sp.index < pd.Timestamp(split)), ("hold-out", sp.index >= pd.Timestamp(split))):
            x = sp[m]
            if len(x) < 8:
                out.append({"idea": name, "h": h, "period": per, "n": len(x)})
                continue
            t = core.nw_t(x.values, lags)
            if per == "hold-out":
                real_t = t
            out.append({"idea": name, "h": h, "period": per, "n": len(x), "IC": np.nan, "t": t, "n_top": len(x),
                        "top_ex_pct": x.mean() * 100, "all_ex_pct": np.nan,
                        "top_net_fut_pct": (x.mean() - 4 * FUT) * 100, "top_net_retail_pct": (x.mean() - 4 * RET) * 100})
        if np.isfinite(real_t) and n_perm:
            oos = d[d["date"] >= pd.Timestamp(split)]
            ts = []
            for _ in range(n_perm):
                o = oos.copy()
                o["s"] = o.groupby("date")["s"].transform(lambda v: rng.permutation(v.values))
                s2 = spreads(o)
                ts.append(core.nw_t(s2.values, lags))
            ts = np.array(ts, dtype=float)
            PLACEBOS.append({"idea": name, "h": h, "hold-out t": real_t, "placebo mean t": np.nanmean(ts),
                             "p (placebo t >= real)": float(np.nanmean(ts >= real_t))})
    return out


def event_test(name, dates, targets, split, horizons, sign, key=None, bench=None, placebo=True, min_gap=10) -> list[dict]:
    """Pooled event study over one or several target series (dict key -> price) with weekly clustering and a
    same-season placebo (on the first target only when there is one; pooled placebo otherwise)."""
    ev = pd.DataFrame(dates)  # columns date, key
    out = []
    for h in horizons:
        parts = []
        for k, g in ev.groupby("key"):
            t = targets.get(k)
            if t is None or len(t) < 300:
                continue
            fr = core.fwd_ret(t, h)
            if bench is not None:
                fr = fr - core.fwd_ret(bench.reindex(t.index).ffill(), h)
            ent = H.entry_dates(pd.DatetimeIndex(g["date"]), t.index)
            parts.append(pd.DataFrame({"date": g["date"].values, "key": k,
                                       "ex": sign * (fr.reindex(ent).values - fr.mean())}))
        d = pd.concat(parts).dropna() if parts else pd.DataFrame(columns=["date", "ex"])
        d["date"] = pd.to_datetime(d["date"])
        real_t = np.nan
        for per, m in (("in-sample", d["date"] < pd.Timestamp(split)), ("hold-out", d["date"] >= pd.Timestamp(split))):
            x = d.loc[m]
            n = len(x)
            wk = x.groupby(x["date"].dt.to_period("W"))["ex"].mean()
            t = wk.mean() / (wk.std() / np.sqrt(len(wk))) if len(wk) > 3 and wk.std() > 0 else np.nan
            if per == "hold-out":
                real_t = t
            legs = 1 if bench is None else 2
            out.append({"idea": name, "h": h, "period": per, "n": n, "IC": np.nan, "t": t, "n_top": n,
                        "top_ex_pct": x["ex"].mean() * 100 if n else np.nan,
                        "top_net_fut_pct": (x["ex"].mean() - 2 * FUT * legs) * 100 if n else np.nan,
                        "top_net_retail_pct": (x["ex"].mean() - 2 * RET * legs) * 100 if n else np.nan})
        if placebo and np.isfinite(real_t):
            # same-season random-date placebo, pooled over keys: each event gets a random day within +-30 days
            rng = np.random.default_rng(3)
            pools = []
            for k, g in ev.groupby("key"):
                t = targets.get(k)
                if t is None or len(t) < 300:
                    continue
                fr = core.fwd_ret(t, h)
                if bench is not None:
                    fr = fr - core.fwd_ret(bench.reindex(t.index).ffill(), h)
                fr = (fr - fr.mean()).dropna()
                ent = H.entry_dates(pd.DatetimeIndex(g["date"]), t.index)
                for dt, e in zip(g["date"], ent):
                    if pd.isna(e) or pd.Timestamp(dt) < pd.Timestamp(split):
                        continue
                    pool = fr[(fr.index >= e - pd.Timedelta(days=30)) & (fr.index <= e + pd.Timedelta(days=30))]
                    if len(pool) > 5:
                        pools.append((pd.Timestamp(dt), pool.values))
            if len(pools) > 5:
                ts = []
                for _ in range(500):
                    df = pd.DataFrame({"date": [p[0] for p in pools],
                                       "ex": [sign * p[1][rng.integers(len(p[1]))] for p in pools]})
                    wk = df.groupby(df["date"].dt.to_period("W"))["ex"].mean()
                    ts.append(wk.mean() / (wk.std() / np.sqrt(len(wk))) if wk.std() > 0 and len(wk) > 3 else np.nan)
                ts = np.array(ts, dtype=float)
                PLACEBOS.append({"idea": name, "h": h, "hold-out t": real_t, "placebo mean t": np.nanmean(ts),
                                 "p (placebo t >= real)": float(np.nanmean(ts >= real_t))})
    return out


def weekly(s: pd.Series, how="sum") -> pd.Series:
    r = s.resample("W-FRI")
    return r.sum(min_count=3) if how == "sum" else r.last()


# 1. Wikipedia attention spikes, alone and with a Hacker News buzz spike -> stock vs QQQ
def wiki() -> list[dict]:
    w = pd.read_csv(C / "wiki_daily.csv.gz", index_col=0, parse_dates=True)
    q = H.px("QQQ")
    targets, panel, hnp, runp = {}, [], [], []
    h = pd.read_csv(C / "hn_stories.csv", parse_dates=["date"])
    weeks = pd.date_range("2015-07-10", pd.Timestamp.today(), freq="W-FRI")
    for tic in w.columns:
        try:
            p = H.px(tic)
        except FileNotFoundError:
            continue
        targets[tic] = p
        c = weekly(w[tic]).reindex(weeks)
        a = np.log(c) - np.log(c.shift(1).rolling(26, min_periods=13).mean())
        r5 = (p / p.shift(5)).reindex(weeks, method="ffill") / (q / q.shift(5)).reindex(weeks, method="ffill") - 1
        ok = a.notna() & (weeks >= p.index[0] + pd.Timedelta(days=60))
        panel.append(pd.DataFrame({"date": weeks[ok] + pd.Timedelta(days=1), "key": tic, "s": a[ok].values}))
        ok2 = ok & r5.notna()
        runp.append(pd.DataFrame({"date": weeks[ok2] + pd.Timedelta(days=1), "key": tic,
                                  "s": (a[ok2].clip(lower=0) * r5[ok2].clip(lower=0)).values}))
        g = h[h["ticker"] == tic]
        if len(g):
            hc = g.set_index("date").resample("W-FRI").size().reindex(weeks, fill_value=0).astype(float)
            hb = np.log1p(hc) - np.log1p(hc.shift(1).rolling(26, min_periods=13).mean())
            both = ok & (hb > 0.5) & (a > 0.3)
            hnp.append(pd.DataFrame({"date": weeks[ok] + pd.Timedelta(days=1), "key": tic, "s": both[ok].astype(float).values}))
    split = "2021-01-01"
    rows = panel_test("1a Wikipedia pageview spike (week vs prior 26) -> stock vs QQQ (short the spike)", pd.concat(panel),
                      targets, q, split, (5, 20), -1)
    rows += panel_test("1b ...spike x stock beat QQQ over the same week (hype)", pd.concat(runp), targets, q, split, (5, 20), -1)
    rows += panel_test("1c ...Wikipedia spike AND Hacker News buzz spike the same week (double attention)", pd.concat(hnp),
                       targets, q, split, (5, 20), -1)
    return rows


# 2. npm download growth (developer adoption) alone and with Wikipedia attention -> stock vs QQQ
def npm() -> list[dict]:
    n = pd.read_csv(C / "npm_daily.csv.gz", index_col=0, parse_dates=True)
    w = pd.read_csv(C / "wiki_daily.csv.gz", index_col=0, parse_dates=True)
    q = H.px("QQQ")
    weeks = pd.date_range("2015-07-10", pd.Timestamp.today(), freq="W-FRI")
    by = {}
    for col in n.columns:
        pkg, tic = col.split("|")
        by.setdefault(tic, []).append(n[col])
    panel, comp, targets = [], [], {}
    for tic, ss in by.items():
        try:
            p = H.px(tic)
        except FileNotFoundError:
            continue
        targets[tic] = p
        c = pd.concat(ss, axis=1).sum(axis=1, min_count=1)
        c = weekly(c).reindex(weeks)
        g = np.log(c) - np.log(c.shift(1).rolling(26, min_periods=13).mean())
        ok = g.notna() & (weeks >= p.index[0] + pd.Timedelta(days=60))
        panel.append(pd.DataFrame({"date": weeks[ok] + pd.Timedelta(days=1), "key": tic, "s": g[ok].values}))
        if tic in w.columns:
            wc = weekly(w[tic]).reindex(weeks)
            a = np.log(wc) - np.log(wc.shift(1).rolling(26, min_periods=13).mean())
            ok2 = ok & a.notna()
            comp.append(pd.DataFrame({"date": weeks[ok2] + pd.Timedelta(days=1), "key": tic, "g": g[ok2].values, "a": a[ok2].values}))
    split = "2020-01-01"
    rows = panel_test("2a npm download growth (week vs prior 26) -> stock vs QQQ (long the growth)", pd.concat(panel), targets, q,
                      split, (5, 20), 1)
    c = pd.concat(comp)
    c["s"] = c.groupby("date")["g"].rank(pct=True) + c.groupby("date")["a"].rank(pct=True)
    rows += panel_test("2b ...npm growth rank + Wikipedia growth rank (developers and public both looking)", c[["date", "key", "s"]],
                       targets, q, split, (5, 20), 1)
    return rows


# 3. bookmaker-friendly weekends (favourites fail) in the Premier League and the NFL -> UK / US betting shares
def bookies() -> list[dict]:
    e = pd.read_csv(C / "epl_odds.csv", parse_dates=["date"])
    fav_p = e[["ph", "pa"]].max(axis=1)
    fav_won = np.where(e["ph"] >= e["pa"], e["res"] == "H", e["res"] == "A")
    e["sur"] = fav_won.astype(float) - fav_p
    e["wk"] = e["date"].dt.to_period("W-SUN").dt.end_time.dt.normalize()  # Sunday
    epl = e.groupby("wk")["sur"].agg(["mean", "size"])
    epl = epl[epl["size"] >= 5]["mean"]
    g = pd.read_csv(C / "nfl_games.csv.gz", parse_dates=["gameday"])
    g = g[g["game_type"].isin(["REG", "WC", "DIV", "CON"]) & g["spread_line"].notna() & g["home_score"].notna()]
    margin = g["home_score"] - g["away_score"]
    cover = np.where(margin == g["spread_line"], np.nan,
                     np.where(g["spread_line"] > 0, margin > g["spread_line"], margin < g["spread_line"]))
    g = g.assign(cov=cover)
    g["wk"] = g["gameday"].dt.to_period("W-SUN").dt.end_time.dt.normalize()
    nfl = g.groupby("wk")["cov"].agg(["mean", "size"])
    nfl = nfl[nfl["size"] >= 8]["mean"] - 0.5  # share of favourites covering vs 50%
    # bookmaker-friendly = favourites underperform; signal known on Sunday night, entry Monday close
    s_epl = -epl
    s_nfl = -nfl
    uk = H.basket([s for s in ("FLTR.L", "ENT.L", "EVOK.L") if (C / f"px_{s}.csv").exists()])
    ftmc = H.px("^FTMC")
    us = H.basket(["DKNG", "PENN", "CZR", "MGM"])
    spy = H.px("SPY")
    rows = ts_test("3a Premier League weekend where favourites failed (bookie-friendly) -> UK bookmakers vs FTSE 250", s_epl,
                   uk, ftmc, "2014-01-01", (1, 5), 7)
    rows += ts_test("3b NFL week where favourites failed to cover -> US sportsbook operators vs SPY (2018-)", s_nfl[s_nfl.index >= "2018-06-01"],
                    us[us.index >= "2018-06-01"], spy, "2022-01-01", (1, 5), 7)
    z = lambda s: (s - s.mean()) / s.std()
    both = pd.concat([z(s_epl), z(s_nfl)], axis=1, join="inner").min(axis=1)  # both leagues bookie-friendly
    rows += ts_test("3c ...both leagues bookie-friendly the same weekend (min of the two z-scores) -> UK bookmakers vs FTSE 250",
                    both, uk, ftmc, "2014-01-01", (1, 5), 7)
    return rows


# 4. Super Bowl indicator (and with the US election-cycle year)
def superbowl() -> list[dict]:
    g = pd.read_csv(C / "nfl_games.csv.gz", parse_dates=["gameday"])
    sb = g[g["game_type"] == "SB"].copy()
    afc = {"BAL", "BUF", "CIN", "CLE", "DEN", "HOU", "IND", "JAX", "KC", "LV", "OAK", "LAC", "SD", "MIA", "NE", "NYJ", "PIT", "TEN"}
    orig = {"IND", "PIT", "CLE", "BAL"}  # pre-merger NFL clubs now in the AFC (classic indicator counts them as NFC)
    sb["winner"] = np.where(sb["home_score"] > sb["away_score"], sb["home_team"], sb["away_team"])
    sb["nfc"] = ~sb["winner"].isin(afc)
    sb["orig"] = sb["nfc"] | sb["winner"].isin(orig)
    p = H.px("_GSPC")
    rows = []
    for i, r in sb.iterrows():
        d = r["gameday"]
        e = p.index[p.index > d]
        if not len(e):
            continue
        e = e[0]
        end = p[(p.index.year == e.year)].index[-1]
        if (end - e).days < 200:
            continue
        rows.append({"date": d, "year": e.year, "ret": p[end] / p[e] - 1, "orig": r["orig"], "nfc": r["nfc"]})
    d = pd.DataFrame(rows)
    mu = d["ret"].mean()
    out = []
    for name, col, mask in (("4a Super Bowl indicator (winner from the original NFL = up year) -> S&P 500, rest of year", "orig", d["year"] > 0),
                            ("4b ...strict NFC vs AFC version", "nfc", d["year"] > 0),
                            ("4c ...indicator in years 3 and 4 of the presidential cycle only", "orig", d["year"] % 4 >= 3)):
        x = d[mask].copy()
        x["ex"] = np.where(x[col], 1, -1) * (x["ret"] - mu)
        for per, m in (("in-sample", x["date"] < "2000-01-01"), ("hold-out", x["date"] >= "2000-01-01")):
            y = x.loc[m, "ex"]
            n = len(y)
            t = y.mean() / (y.std() / np.sqrt(n)) if n > 3 and y.std() > 0 else np.nan
            out.append({"idea": name, "h": 200, "period": per, "n": n, "IC": np.nan, "t": t, "n_top": n,
                        "top_ex_pct": y.mean() * 100 if n else np.nan, "top_net_fut_pct": (y.mean() - 2 * FUT) * 100 if n else np.nan,
                        "top_net_retail_pct": (y.mean() - 2 * RET) * 100 if n else np.nan})
        # placebo: random win/loss labels, 5000 draws of the hold-out t
        rng = np.random.default_rng(4)
        o = x[x["date"] >= "2000-01-01"]
        real = out[-1]["t"]
        ts = []
        for _ in range(3000):
            lab = rng.choice([-1, 1], len(o))
            y = lab * (o["ret"].values - mu)
            ts.append(y.mean() / (y.std() / np.sqrt(len(y))) if y.std() > 0 else np.nan)
        if np.isfinite(real):
            PLACEBOS.append({"idea": name, "h": 200, "hold-out t": real, "placebo mean t": float(np.nanmean(ts)),
                             "p (placebo t >= real)": float(np.nanmean(np.array(ts) >= real))})
    return out


# 5. lunar-calendar festivals: Ramadan, Lunar New Year, Diwali -> local stock indices
def festivals() -> list[dict]:
    f = pd.read_csv(C / "festival_dates.csv", parse_dates=["date"])
    t = {k: H.px(k) for k in ("_JKSE", "_KLSE", "_TASI.SR", "_CASE30", "_HSI", "_KS11", "_TWII", "_STI", "_BSESN", "_NSEI")
         if (C / f"px_{k}.csv").exists()}
    muslim = {k: v for k, v in t.items() if k in ("_JKSE", "_KLSE", "_TASI.SR", "_CASE30")}
    cny = {k: v for k, v in t.items() if k in ("_HSI", "_KS11", "_TWII", "_STI")}
    ind = {k: v for k, v in t.items() if k in ("_BSESN", "_NSEI")}

    def ev(event, shift, keys, cond=None):
        d = f[f["event"] == event]
        if cond is not None:
            d = d[cond(d["date"])]
        return [{"date": x + pd.Timedelta(days=shift), "key": k} for x in d["date"] for k in keys]
    rows = event_test("5a Ramadan: buy the index 1 day before the start, hold 20 days (Indonesia, Malaysia, Saudi, Egypt)",
                      ev("ramadan_start", -1, muslim), muslim, "2010-01-01", (20,), 1)
    rows += event_test("5b ...Ramadan falling in the long-day half of the year (April-September) only",
                       ev("ramadan_start", -1, muslim, lambda s: s.dt.month.isin(range(4, 10))), muslim, "2010-01-01", (20,), 1)
    rows += event_test("5c Lunar New Year: buy 8 days before, hold 5 days (Hong Kong, Korea, Taiwan, Singapore)",
                       ev("lunar_new_year", -8, cny), cny, "2010-01-01", (5,), 1)
    rows += event_test("5d Diwali: buy 5 days before, hold 5 days (Sensex, Nifty; hand-entered dates)",
                       ev("diwali", -5, ind), ind, "2010-01-01", (5,), 1)
    return rows


# 6. Friday the 13th, alone and on a full moon -> S&P 500 and FTSE 100
def friday13() -> list[dict]:
    days = pd.date_range("1950-01-01", "2026-11-30", freq="D")
    f13 = days[(days.dayofweek == 4) & (days.day == 13)]
    moon = core.moon_age(f13)
    full = np.abs(moon - core.SYNODIC / 2) <= 2.0
    t = {"GSPC": H.px("_GSPC"), "FTSE": H.px("_FTSE")}
    # known date = Wednesday 11th: entry Thursday close, h=1 -> Friday close
    ev_all = [{"date": x - pd.Timedelta(days=2), "key": k} for x in f13 for k in t]
    ev_full = [{"date": x - pd.Timedelta(days=2), "key": k} for x, m in zip(f13, full) if m for k in t]
    rows = event_test("6a Friday the 13th -> S&P 500 and FTSE 100 on the day (short)", ev_all, t, "1990-01-01", (1,), -1)
    rows += event_test("6b ...Friday the 13th within 2 days of a full moon (short)", ev_full, t, "1990-01-01", (1,), -1)
    return rows


# 7. crypto on-chain and sentiment -> Bitcoin
def crypto() -> list[dict]:
    c = pd.read_csv(C / "chain_daily.csv", index_col=0, parse_dates=True)
    fng = pd.read_csv(C / "fng.csv", index_col=0, parse_dates=True)["fng"]
    st = pd.read_csv(C / "stablecoins.csv", index_col=0, parse_dates=True)["stable"]
    btc = H.px("BTC-USD")
    wk = pd.date_range("2014-12-05", c.index[-1], freq="W-FRI")

    def wk_last(s):
        return s.reindex(s.index.union(wk)).ffill().reindex(wk)
    addr = c["n-unique-addresses"].rolling(7, min_periods=5).mean()
    a = np.log(wk_last(addr))
    a_z = a - a.shift(1).rolling(26, min_periods=13).mean()
    s_ = np.log(wk_last(st[st > 1e8]))
    s_g = s_ - s_.shift(4)
    f = wk_last(fng)
    sig_a = a_z.dropna()
    sig_a.index = sig_a.index + pd.Timedelta(days=1)
    sig_s = s_g.dropna()
    sig_s.index = sig_s.index + pd.Timedelta(days=1)
    z = lambda s: (s - s.mean()) / s.std()
    comb = (z(a_z) - z(f)).dropna()
    comb.index = comb.index + pd.Timedelta(days=1)
    rows = ts_test("7a Bitcoin active-address growth (week vs prior 26) -> BTC, long when growing", sig_a, btc, None, "2021-01-01", (1, 5), 7)
    rows += ts_test("7b Stablecoin supply 4-week growth (DefiLlama) -> BTC, long when growing", sig_s, btc, None, "2021-01-01", (1, 5), 7)
    rows += ts_test("7c Active-address growth AND fear (Fear & Greed low): contrarian composite -> BTC", comb, btc, None, "2021-01-01", (1, 5), 7)
    return rows


# 8. box office weekend gross (vs same week of previous 5 years) and chart mood -> cinemas and the S&P
def boxoffice() -> list[dict]:
    b = pd.read_csv(C / "boxoffice_weekends.csv", parse_dates=["end"])
    b = b[b["end"].dt.dayofweek == 6].sort_values("gross").drop_duplicates("end").sort_values("end").set_index("end")
    g = np.log(b["gross"])
    anom = H.anomaly_same_period(g, pd.Series(b.index.isocalendar().week.values, index=b.index), years=5, min_years=3)
    cin = H.basket([s for s in ("CNK", "AMC", "IMAX") if (C / f"px_{s}.csv").exists()])
    spy = H.px("SPY")
    # chart-mood composite shares code with idea 9
    mood = billboard_mood()
    sig = anom.dropna()
    rows = ts_test("8a Box-office weekend gross vs same week of the past 5 years -> cinema chains (Cinemark, AMC, IMAX) vs SPY", sig, cin, spy,
                   "2015-01-01", (1, 5), 7)
    z = lambda s: (s - s.mean()) / s.std()
    comp = (z(anom.dropna()) + z(mood.reindex(anom.dropna().index, method="nearest", tolerance=pd.Timedelta(days=7)).dropna())).dropna()
    rows += ts_test("8b ...box office anomaly + upbeat Billboard titles (culture-boom composite) -> cinema chains vs SPY", comp, cin, spy,
                    "2015-01-01", (1, 5), 7)
    return rows


SAD = {"cry", "crying", "tears", "tear", "broken", "break", "hate", "lonely", "alone", "pain", "goodbye", "die", "dead", "hurt",
       "sad", "lost", "sorry", "gone", "blue", "blues", "bleed", "fall", "falling", "miss", "lies", "liar", "killer", "kill",
       "dark", "cold", "rain", "regret", "ghost", "trouble", "bad", "devil", "hell"}
HAPPY = {"happy", "party", "dance", "dancing", "fun", "sunshine", "smile", "good", "love", "great", "best", "tonight", "feel",
         "summer", "shine", "dream", "paradise", "joy", "celebrate", "yeah", "sweet", "beautiful", "heaven", "baby"}


def billboard_mood() -> pd.Series:
    """Weekly Hot 100 title mood = share of titles with a happy word minus share with a sad word, minus its mean over
    the previous 52 weeks. Indexed by chart date (a Saturday; the chart is published days earlier, so using the Saturday
    date as the known date is conservative)."""
    b = pd.read_csv(C / "billboard_titles.csv.gz", parse_dates=["chart_week"])
    words = b["title"].str.findall(r"[a-z']+")
    b["sad"] = words.apply(lambda w: bool(SAD & set(w)))
    b["happy"] = words.apply(lambda w: bool(HAPPY & set(w)))
    m = b.groupby("chart_week")[["happy", "sad"]].mean()
    net = m["happy"] - m["sad"]
    return net - net.shift(1).rolling(52, min_periods=26).mean()


def billboard() -> list[dict]:
    mood = billboard_mood().dropna()
    spx = H.px("_GSPC")
    cl = core.cloud_anomaly(pd.read_csv(C / "cloud_morning.csv", index_col=0, parse_dates=True)["nyc"])
    cl5 = cl.rolling(5, min_periods=3).mean()
    clw = cl5.reindex(mood.index, method="ffill")
    z = lambda s: (s - s.mean()) / s.std()
    comp = (z(mood) - z(clw)).dropna()  # upbeat titles and clear skies = high
    rows = ts_test("9a Billboard Hot 100 title mood (happy minus sad words, vs prior 52 weeks) -> S&P 500, long when upbeat", mood, spx, None,
                   "1990-01-01", (1, 5), 7)
    rows += ts_test("9b ...title mood and NYC morning gloom together (cloud anomaly, same week) -> S&P 500", comp, spx, None,
                    "1990-01-01", (1, 5), 7)
    return rows


# 10. calibration placebo: Powerball draw numbers (random by construction) -> S&P 500
def powerball() -> list[dict]:
    p = pd.read_csv(C / "powerball.csv", parse_dates=["date"]).set_index("date")
    spx = H.px("_GSPC")
    rows = ts_test("10a Calibration placebo: Powerball white-ball sum (z-score) -> S&P 500 (random by construction)",
                   (p["sum"] - 163) / 40, spx, None, "2018-01-01", (1, 5), 3)
    rows += ts_test("10b Calibration placebo: Powerball count of balls above 34 -> S&P 500", p["high"].astype(float), spx, None,
                    "2018-01-01", (1, 5), 3)
    return rows


IDEAS = [wiki, npm, bookies, superbowl, festivals, friday13, crypto, boxoffice, billboard, powerball]


def run_all() -> pd.DataFrame:
    rows = []
    for f in IDEAS:
        try:
            rows += f()
            print("done", f.__name__, flush=True)
        except FileNotFoundError as e:
            print("skip", f.__name__, e)
    return pd.DataFrame(rows)
