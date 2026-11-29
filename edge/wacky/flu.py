"""Idea 2, "sick and cold": flu running hotter than usual (CDC ILINet) plus an unusually cold week (CPC
population-weighted heating degree days) -> flu/cold-exposed US stocks beat the market over the next weeks?

Signal per epiweek w (Oct-Mar only), fixed in advance:
  U    = log(wILI_w, as first published where available, 2003 on) - log(mean wILI of the same week number over the previous 5 seasons)
  cold = HDD over the week minus the mean HDD of the same week over the previous 10 years (needs 3)
  F    = z(U) + z(cold), z-scored with in-sample mean/std only
Timing: ILINet for week w is published on the Friday after it ends, so entry is the first close >= 9 days
after week end (the Monday after publication). Targets: an equal-weight basket of tissue/cleaning/cold-remedy,
pharmacy, flu-drug and flu-test names (KMB, CLX, CHD, PG, CVS, GILD, QDEL) minus SPY, and QDEL alone.
"""
import numpy as np
import pandas as pd

from edge.wacky import core

BASKET = ["KMB", "CLX", "CHD", "PG", "CVS", "GILD", "QDEL"]
SPLIT = "2014-07-01"
SEASON_WEEKS = set(range(40, 54)) | set(range(1, 13))
COSTS = {"futures-level 0.05%": 0.0005, "retail 2.5% round trip": 0.0125}


def epiweek_end(ew: int) -> pd.Timestamp:
    y, w = divmod(int(ew), 100)
    jan4 = pd.Timestamp(year=y, month=1, day=4)
    start = jan4 - pd.Timedelta(days=(jan4.weekday() + 1) % 7)  # Sunday on/before 4 Jan
    return start + pd.Timedelta(days=6 + 7 * (w - 1))


LIVE_HDD = core.C / "cpc_hdd_live.csv"


def load_hdd() -> pd.Series:
    """CONUS population-weighted HDD: the energy study's cache plus any newer days fetched by the forward log."""
    dd = pd.read_csv("data/energy_cache/cpc_dd.csv", index_col=0, parse_dates=True)["Population.Heating"]
    if LIVE_HDD.exists():
        live = pd.read_csv(LIVE_HDD, index_col=0, parse_dates=True).iloc[:, 0]
        dd = pd.concat([dd, live[live.index > dd.index[-1]]])
    return dd.sort_index()


def weekly_signal() -> pd.DataFrame:
    f = pd.read_csv(core.C / "flu_nat.csv")
    f["end"] = f["epiweek"].map(epiweek_end)
    f["year"], f["wk"] = f["epiweek"] // 100, f["epiweek"] % 100
    if "wili_first" in f:  # as first published (no revision look-ahead) wherever the archive has it
        f["wili"] = f["wili_first"].fillna(f["wili"])
    f = f.sort_values("end").reset_index(drop=True)
    base = []
    for _, row in f.iterrows():
        prev = f[(f["wk"] == row["wk"]) & (f["year"] < row["year"]) & (f["year"] >= row["year"] - 5)]["wili"]
        base.append(prev.mean() if len(prev) >= 3 else np.nan)
    f["U"] = np.log(f["wili"]) - np.log(pd.Series(base))
    dd = load_hdd()
    f["hdd"] = [dd.loc[e - pd.Timedelta(days=6):e].sum() if (e - pd.Timedelta(days=6)) >= dd.index[0] else np.nan
                for e in f["end"]]
    cold = []
    for _, row in f.iterrows():
        prev = f[(f["wk"] == row["wk"]) & (f["year"] < row["year"]) & (f["year"] >= row["year"] - 10)]["hdd"].dropna()
        cold.append(row["hdd"] - prev.mean() if len(prev) >= 3 else np.nan)
    f["cold"] = cold
    f = f[f["wk"].isin(SEASON_WEEKS)].dropna(subset=["U", "cold"]).copy()
    ins = f["end"] < SPLIT
    for c in ("U", "cold"):
        f[c + "_z"] = (f[c] - f.loc[ins, c].mean()) / f.loc[ins, c].std()
    f["F"] = f["U_z"] + f["cold_z"]
    return f


def run() -> dict:
    f = weekly_signal()
    spy = core.px("SPY")
    rets = pd.DataFrame({t: core.px(t).pct_change() for t in BASKET}).reindex(spy.index)
    basket = (1 + rets.mean(axis=1, skipna=True)).cumprod()
    targets = {"basket minus SPY": (basket, spy), "QDEL minus SPY": (core.px("QDEL").reindex(spy.index), spy)}
    rows, strat_rows = [], []
    dates = spy.index
    f["entry"] = [dates[dates.searchsorted(e + pd.Timedelta(days=9))] if dates.searchsorted(e + pd.Timedelta(days=9)) < len(dates) else pd.NaT
                  for e in f["end"]]
    f = f.dropna(subset=["entry"])
    for tname, (a, b) in targets.items():
        for h in (5, 20):
            ex = (core.fwd_ret(a, h) - core.fwd_ret(b, h)).reindex(f["entry"].values).values
            d = f.assign(ex=ex).dropna(subset=["ex"])
            for per, m in (("in-sample", d["end"] < SPLIT), ("hold-out", d["end"] >= SPLIT)):
                dd_ = d[m]
                for sig in ("U_z", "cold_z", "F"):
                    ic = dd_[sig].rank().corr(dd_["ex"].rank())
                    # NW t on the signal-weighted excess (sign of signal x return)
                    t = core.nw_t(np.sign(dd_[sig]) * dd_["ex"], lags=max(1, h // 5))
                    rows.append({"target": tname, "horizon_d": h, "period": per, "signal": sig, "rank_IC": ic,
                                 "t_signed": t, "n_weeks": len(dd_)})
        # strategy: each week, if F above the in-sample 2/3 quantile, long target vs SPY for 5 days
        ex5 = (core.fwd_ret(a, 5) - core.fwd_ret(b, 5)).reindex(f["entry"].values).values
        d = f.assign(ex=ex5).dropna(subset=["ex"])
        thr = d.loc[d["end"] < SPLIT, "F"].quantile(2 / 3)
        for per, m in (("in-sample", d["end"] < SPLIT), ("hold-out", d["end"] >= SPLIT)):
            dd_ = d[m]
            pos = (dd_["F"] > thr).astype(float)
            for cname, c in COSTS.items():
                # two legs (target and SPY hedge), each changed when position changes
                turn = pos.diff().abs().fillna(pos)
                pnl = pos * dd_["ex"] - turn * 2 * c
                strat_rows.append({"target": tname, "period": per, "cost": cname, "weeks_in": int(pos.sum()),
                                   "mean_ex_when_on_pct": dd_.loc[pos > 0, "ex"].mean() * 100,
                                   "mean_ex_when_off_pct": dd_.loc[pos == 0, "ex"].mean() * 100,
                                   "total_net_pct": pnl.sum() * 100, "t_net": core.nw_t(pnl[pos > 0] if pos.sum() > 9 else pnl, 1)})
    return {"ic": rows, "strategy": strat_rows, "n_weeks": len(f)}


def robustness(n_perm: int = 2000) -> dict:
    """Hold-out 5-day checks: excluding COVID (Jan 2020 - Jun 2021), beta-hedged (in-sample beta),
    a season-swap placebo (each hold-out season gets another season's signal path), and per-name ICs."""
    f = weekly_signal()
    spy = core.px("SPY")
    d = spy.index
    f["entry"] = [d[min(d.searchsorted(e + pd.Timedelta(days=9)), len(d) - 1)] for e in f["end"]]
    f["season"] = np.where(f["end"].dt.month >= 7, f["end"].dt.year, f["end"].dt.year - 1)
    f["pos"] = f.groupby("season").cumcount()
    rets = pd.DataFrame({t: core.px(t).pct_change() for t in BASKET}).reindex(d)
    basket = (1 + rets.mean(axis=1)).cumprod()
    r = pd.DataFrame({"b": basket.pct_change(), "s": spy.pct_change()}).dropna()
    beta = float(np.polyfit(r.loc[:SPLIT, "s"], r.loc[:SPLIT, "b"], 1)[0])
    ic = lambda x, y: x.rank().corr(y.rank())
    out = {"beta": beta}
    for h in (5, 20):
        f[f"ex{h}"] = (core.fwd_ret(basket, h) - core.fwd_ret(spy, h)).reindex(f["entry"].values).values
        f[f"hx{h}"] = (core.fwd_ret(basket, h) - beta * core.fwd_ret(spy, h)).reindex(f["entry"].values).values
    oos = f[f["end"] >= SPLIT].dropna(subset=["ex5"])
    covid = (oos["end"] >= "2020-01-01") & (oos["end"] < "2021-07-01")
    rows = []
    for name, sub in (("hold-out, all", oos), ("hold-out, ex-COVID", oos[~covid])):
        for col, lab in (("ex5", "minus SPY"), ("hx5", "beta-hedged")):
            rows.append({"sample": name, "target": lab, "IC_5d": ic(sub["F"], sub[col]),
                         "t": core.nw_t(np.sign(sub["F"]) * sub[col], 1), "weeks": len(sub)})
    out["rows"] = rows
    by_season = oos.groupby("season").apply(lambda g: ic(g["F"], g["ex5"]))
    out["seasons_positive"] = (int((by_season > 0).sum()), int(by_season.notna().sum()))
    rng = np.random.default_rng(0)
    piv = f.pivot_table(index="season", columns="pos", values="F")
    seasons, real, null = f["season"].unique(), ic(oos["F"], oos["ex5"]), []
    for _ in range(n_perm):
        perm = dict(zip(oos["season"].unique(), rng.choice(seasons, size=oos["season"].nunique(), replace=False)))
        fake = pd.Series([piv.loc[perm[s]].get(p, np.nan) for s, p in zip(oos["season"], oos["pos"])], index=oos.index)
        null.append(fake.rank().corr(oos["ex5"].rank()))
    out["placebo_p"] = float(np.mean(np.array(null) >= real))
    names = []
    for t in BASKET:
        ex = (core.fwd_ret(core.px(t).reindex(d), 5) - core.fwd_ret(spy, 5)).reindex(f["entry"].values).values
        g = f.assign(ex=ex).dropna(subset=["ex"])
        names.append({"ticker": t, "IC_in": ic(g.loc[g["end"] < SPLIT, "F"], g.loc[g["end"] < SPLIT, "ex"]),
                      "IC_out": ic(g.loc[g["end"] >= SPLIT, "F"], g.loc[g["end"] >= SPLIT, "ex"])})
    out["names"] = names
    return out
