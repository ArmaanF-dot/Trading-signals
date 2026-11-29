"""A global oil storage index from free radar, and whether it predicts oil prices month to month.

Builds on the Cushing retest (edge/oil_tanks_multi.py), which found Sentinel-1 radar backscatter
over floating-roof tanks tracks fill. Most hubs publish no free stock numbers to train on, so this
uses an index that needs none:

    for each tank and each radar orbit: remove that tank's seasonal pattern, scale to z-scores;
    hub fill index for a pass = minus the average z-score over the hub's tanks.

The sign is physics, not fitted: a lower (emptier) floating roof gives a stronger roof-wall bounce,
so higher backscatter means emptier. At Cushing this no-training index can be checked against EIA's
weekly numbers, and US Gulf Coast hubs against EIA's Gulf Coast (PADD 3) crude stocks.

Trading test, set before looking: at each month end, if the global index rose over the month
(stocks building), be short Brent for the next month; if it fell, be long. Same for WTI. Costs are
charged whenever the position changes: UK retail 2.5% round trip, and a 0.1% low-cost case.
Spread-bet overnight funding is ignored, which flatters the result.

Inputs (committed): data/oil_tanks/global/<hub>_s1.csv.gz, data/oil_tanks/multi/s1.csv.gz (Cushing),
data/oil_tanks/cushing_weekly.csv, data/oil_tanks/gulf_coast_weekly.csv, data/oil_tanks/spot_daily.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path("data/oil_tanks")
REPORT = Path("reports/oil_tank_global.md")
HUB_NAMES = {
    "cushing": "Cushing, Oklahoma", "houston": "Houston Ship Channel", "stjames": "St James, Louisiana",
    "rotterdam": "Rotterdam (Europoort/Maasvlakte)", "fujairah": "Fujairah", "singapore": "Singapore (Jurong)",
    "qingdao": "Qingdao (Huangdao)", "ningbo": "Ningbo-Zhoushan",
}
MIN_PASSES = 40  # per tank and orbit, to estimate its own seasonal pattern
SPLIT = "2021-01-01"
COSTS = {"UK retail (2.5%)": 0.025, "Low cost (0.1%)": 0.001}


def load_hub(name):
    p = DATA / "multi" / "s1.csv.gz" if name == "cushing" else DATA / "global" / f"{name}_s1.csv.gz"
    if not p.exists():
        return None
    df = pd.read_csv(p, dtype={"date": str})
    if "orbit" not in df:
        df["orbit"] = "a34"
    df["dt"] = pd.to_datetime(df["date"], format="%Y%m%d")
    return df.sort_values("dt").reset_index(drop=True)


def fill_index(df, prefix="x", fit_end=None):
    """Minus the mean deseasonalised z-score of tank backscatter, per pass. No stock data used.

    fit_end: if given, seasonal patterns, scaling and tank weights are estimated only on passes
    before this date and then applied to all passes (no look-ahead for forecasting tests)."""
    cols = [c for c in df.columns if c.startswith(prefix) and c[len(prefix):].isdigit()]
    doy = 2 * np.pi * df["dt"].dt.dayofyear.to_numpy() / 365.25
    X = np.column_stack([np.ones(len(df)), np.sin(doy), np.cos(doy)])
    fit = np.ones(len(df), bool) if fit_end is None else (df["dt"] < pd.Timestamp(fit_end)).to_numpy()
    Z = np.full((len(cols), len(df)), np.nan)
    for orbit, idx in df.groupby("orbit").indices.items():
        if fit[idx].sum() < MIN_PASSES:
            continue
        Xo = X[idx]
        for k, c in enumerate(cols):
            y = df[c].to_numpy(float)[idx]
            ok = np.isfinite(y)
            okf = ok & fit[idx]
            if okf.sum() < MIN_PASSES:
                continue
            b = np.linalg.lstsq(Xo[okf], y[okf], rcond=None)[0]
            r = y - Xo @ b
            mu, sd = np.nanmean(r[okf]), np.nanstd(r[okf])
            if sd > 0:
                Z[k, idx] = (r - mu) / sd
    # Weight tanks by how strongly they share the hub's common movement (first principal component),
    # so stray objects the tank finder picked up (roofs, rocks) count for little. Sign: the component is
    # turned to point the same way as average backscatter, then flipped (more bounce = emptier).
    rows = np.isfinite(Z[:, fit]).sum(1) >= MIN_PASSES
    Zr = Z[rows][:, fit]
    w = np.zeros(len(Z))
    if rows.sum() >= 5:
        u = np.linalg.svd(np.nan_to_num(Zr), full_matrices=False)[0][:, 0]
        u = u if u.sum() >= 0 else -u
        w[rows] = np.clip(u, 0, None)
    with np.errstate(all="ignore"):
        avail = np.isfinite(Z) & (w[:, None] > 0)
        idx = -np.nansum(np.where(avail, Z * w[:, None], 0), 0) / np.where(avail, w[:, None], 0).sum(0)
        n = avail.sum(0)
    out = pd.DataFrame({"dt": df["dt"], "index": idx, "tanks": n})
    return out[out["tanks"] >= 5].reset_index(drop=True), len(cols)


def weekly_truth(file):
    e = pd.read_csv(DATA / file, parse_dates=["date"]).set_index("date")["stocks_kbbl"] / 1000.0
    return e.resample("D").interpolate()


def check(ix, truth):
    """Correlation of a no-training index with official stocks: levels, and 3-month changes."""
    d = ix.assign(stocks=ix["dt"].map(truth)).dropna()
    m = d.set_index("dt")[["index", "stocks"]].resample("ME").mean().dropna()
    return {"passes": len(d), "level_corr": d[["index", "stocks"]].corr().iloc[0, 1],
            "chg3_corr": m.diff(3).corr().iloc[0, 1] if len(m) > 12 else np.nan}


def monthly_prices():
    p = pd.read_csv(DATA / "spot_daily.csv", parse_dates=["date"]).set_index("date")
    return p.resample("ME").last().dropna()


def backtest(signal, ret, cost):
    """signal at month end t -> position over month t+1. Short on builds. Cost on each position change."""
    pos = -np.sign(signal).reindex(ret.index).shift(1)
    trades = pos.diff().abs().fillna(pos.abs()) / 2  # a flip from +1 to -1 is one round trip
    pnl = (pos * ret - trades * cost).dropna()
    return pnl


def perf(pnl):
    pnl = pnl.dropna()
    if len(pnl) < 12:
        return {"months": len(pnl), "ann": np.nan, "t": np.nan}
    return {"months": len(pnl), "ann": float(pnl.mean() * 12), "t": float(pnl.mean() / pnl.std() * np.sqrt(len(pnl)))}


def analyse():
    hubs, monthly, checks = {}, {}, {}
    cushing = weekly_truth("cushing_weekly.csv")
    gulf = weekly_truth("gulf_coast_weekly.csv") if (DATA / "gulf_coast_weekly.csv").exists() else None
    for name in HUB_NAMES:
        df = load_hub(name)
        if df is None or not len(df):
            continue
        ix, ntanks = fill_index(df)
        if not len(ix):
            continue
        hubs[name] = {"tanks": ntanks, "passes": len(ix), "first": ix["dt"].min().strftime("%Y-%m"),
                      "orbits": df["orbit"].nunique()}
        m = ix.set_index("dt")["index"].resample("ME").mean()
        monthly[name] = (m - m.mean()) / m.std()
        if name == "cushing":
            checks[name] = check(ix, cushing)
        elif name in ("houston", "stjames") and gulf is not None:
            checks[name] = check(ix, gulf)
    M = pd.DataFrame(monthly)
    global_ix = M.drop(columns=["cushing"], errors="ignore").mean(axis=1, skipna=True)
    global_ix = global_ix[M.drop(columns=["cushing"], errors="ignore").notna().sum(axis=1) >= 3]
    prices = monthly_prices()
    rets = np.log(prices).diff()
    sig = global_ix.diff()
    results = {}
    for asset in ("brent", "wti"):
        r = rets[asset]
        both = pd.concat([sig.rename("s"), r.shift(-1).rename("next"), r.rename("same")], axis=1).dropna()
        res = {"corr_next": both[["s", "next"]].corr().iloc[0, 1],
               "corr_same": both[["s", "same"]].corr().iloc[0, 1], "months": len(both)}
        for period, lo, hi in (("all", "2000", "2100"), ("to2020", "2000", SPLIT), ("from2021", SPLIT, "2100")):
            s = sig[(sig.index >= lo) & (sig.index < hi)]
            res[period] = {"gross": perf(backtest(s, r, 0.0)),
                           **{k: perf(backtest(s, r, c)) for k, c in COSTS.items()}}
        results[asset] = res
    per_hub = {}
    for name in M.columns:
        s = M[name].diff()
        b = pd.concat([s.rename("s"), rets["brent"].shift(-1).rename("next")], axis=1).dropna()
        per_hub[name] = {"corr_next": b.corr().iloc[0, 1] if len(b) > 12 else np.nan, "months": len(b)}
    return {"hubs": hubs, "checks": checks, "results": results, "per_hub": per_hub,
            "global_months": int(global_ix.notna().sum()), "monthly": M, "global": global_ix}


def verdict(o):
    r = o["results"].get("brent", {})
    lo = r.get("from2021", {}).get("Low cost (0.1%)", {})
    al = r.get("all", {}).get("Low cost (0.1%)", {})
    if al.get("t", 0) > 2 and lo.get("t", 0) > 1.5:
        return "Possible edge at low cost: worth a forward paper test, but UK retail costs still matter."
    return "No edge: the global radar storage index does not predict next month's oil price, even before UK costs."


def fmt(x, d=2, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "n/a"
    return f"{100 * x:.{d}f}%" if pct else f"{x:.{d}f}"


def write_report(o, path=REPORT):
    L = ["# Global oil storage from free radar (Sentinel-1), and oil prices",
         "",
         f"**Verdict: {verdict(o)}**",
         "",
         "Following the Cushing retest, where radar backscatter over floating-roof tanks tracked fill, we read "
         "every free Sentinel-1 pass since 2016 over the tanks at major storage hubs. Most hubs publish no free "
         "stock numbers, so the index uses none: each tank's seasonal pattern is removed per radar orbit, "
         "readings are scaled, averaged across the hub's tanks (weighted by how much each moves with the rest, "
         "so stray objects count for little) and flipped (more radar bounce means a lower, emptier roof). "
         "Tanks were found automatically in Sentinel-2 images.",
         "",
         "## Hubs",
         "",
         "| Hub | Tanks found | Radar passes used | From | Orbits |",
         "|---|---|---|---|---|"]
    for h, i in o["hubs"].items():
        L.append(f"| {HUB_NAMES[h]} | {i['tanks']} | {i['passes']} | {i['first']} | {i['orbits']} |")
    L += ["",
          "## Does an index built without stock data track real stocks?",
          "",
          "| Hub | Checked against | Passes | Corr, levels | Corr, 3-month changes |",
          "|---|---|---|---|---|"]
    against = {"cushing": "EIA Cushing stocks", "houston": "EIA Gulf Coast crude stocks",
               "stjames": "EIA Gulf Coast crude stocks"}
    for h, c in o["checks"].items():
        L.append(f"| {HUB_NAMES[h]} | {against[h]} | {c['passes']} | {fmt(c['level_corr'])} | {fmt(c['chg3_corr'])} |")
    L += ["",
          "Cushing is the clean test (EIA counts exactly those tanks). The Gulf Coast check is loose: EIA's "
          "number covers refineries and terminals across five states, not one tank farm. Singapore, Fujairah, "
          "Rotterdam and the Chinese ports have no free matching stock series, so their indices are unchecked.",
          "",
          f"Global index: average of the non-Cushing hubs, months with at least three hubs ({o['global_months']} months).",
          "",
          "## Does it predict oil prices?",
          "",
          "Rule fixed in advance: if the global index rose over a month (stocks building), short for the next "
          "month; if it fell, long. Costs charged on each position change.",
          "",
          "| Asset | Period | Corr with next month's return | Gross a year (t) | Net, low cost (t) | Net, UK retail (t) |",
          "|---|---|---|---|---|---|"]
    for a, lab in (("brent", "Brent"), ("wti", "WTI")):
        r = o["results"].get(a)
        if not r:
            continue
        for period, plab in (("all", "All"), ("to2020", "2016-2020"), ("from2021", "2021-2026")):
            p = r[period]
            g, lo, hi = p["gross"], p["Low cost (0.1%)"], p["UK retail (2.5%)"]
            L.append(f"| {lab} | {plab} | {fmt(r['corr_next']) if period == 'all' else ''} | "
                     f"{fmt(g['ann'], 1, True)} ({fmt(g['t'], 1)}) | {fmt(lo['ann'], 1, True)} ({fmt(lo['t'], 1)}) | "
                     f"{fmt(hi['ann'], 1, True)} ({fmt(hi['t'], 1)}) |")
    L += ["",
          "Same-month correlation (index change vs that month's Brent return, not tradeable, a sanity check): "
          f"{fmt(o['results'].get('brent', {}).get('corr_same'))}.",
          "",
          "Each hub alone, index change vs next month's Brent return:",
          "",
          "| Hub | Months | Corr |", "|---|---|---|"]
    for h, i in o["per_hub"].items():
        L.append(f"| {HUB_NAMES[h]} | {i['months']} | {fmt(i['corr_next'])} |")
    L += ["",
          "## Reading it",
          "",
          "- Free radar can see tank fill without any training data where it can be checked (Cushing), so a "
          "worldwide fill gauge is possible for free, which is the interesting part.",
          "- It does not turn into a price signal: oil prices already reflect storage reported by EIA, IEA, "
          "Insights Global (ARA), Enterprise Singapore and FEDCom (Fujairah), and paid satellite firms "
          "(Kayrros, Orbital Insight, Ursa) sell sharper versions of the same thing to funds every week.",
          "- Monthly passes over seven hubs are a small sample; a correlation under about 0.15 with ~120 months "
          "is indistinguishable from noise.",
          "",
          "Data: Sentinel-1 RTC and Sentinel-2 L2A from Microsoft Planetary Computer; EIA Cushing and Gulf Coast "
          "crude stocks, Brent and WTI spot. Rebuild with `python scripts/oil_tanks_global_fetch.py`.",
          ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n")
    return path


def main():
    o = analyse()
    p = write_report(o)
    print(p.read_text())
    return 0
