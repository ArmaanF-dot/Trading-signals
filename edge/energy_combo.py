"""One combined energy model: every input we have that might matter, at futures-level costs.

Weekly decision at each Friday close, held to the next Friday close, long or short:
- natural gas (UNG, front-month gas futures fund)
- crude oil (USO, front-month WTI futures fund)
UK retail can't buy US ETFs, but the same exposure is available as futures (e.g. micro WTI / Henry Hub
via Interactive Brokers) at roughly 0.02-0.05% a round trip, so the main cost case is 0.05%, with
0.5% and UK spread-bet retail (2.5%) for comparison.

Inputs, each only as known at the Friday close (nothing from later):
gas
  rev     weather-forecast revision lead: mean daily GFS 6-day degree-day revision, Fri-Thu (edge/energy)
  gsurp   EIA gas storage surprise vs a weather model (released Thursday), bearish when positive
  gdev    gas storage vs its 5-year average, bearish when high
crude
  csurp   EIA US commercial crude change (released Wednesday) minus the average change for that week of
          the previous five years, bearish when positive
  ksurp   the same for Cushing
  radar   change over four weeks in the free radar storage index across the non-US hubs (and Cushing)
          from edge/oil_tanks_global, fitted only on passes before the hold-out; bearish when rising
both
  carry   20-day return of the front-month fund minus the 12-month fund (UNL, USL): positive in
          backwardation, when holding the front pays
  mom     20-day return of the fund itself (trend)

Two ways to combine, both fixed before the hold-out:
  signs   equal-weight sum of z-scored inputs with the sign economics says (no fitting at all)
  ridge   ridge regression of next week's return on the inputs, fitted on the training weeks only
Position = sign of the score. Training/hold-out: gas 2021-04 (forecast archive start) to 2023 / 2024 on;
crude 2016-2022 / 2023 on. Scaling of every input uses training weeks only.
"""
from pathlib import Path

import numpy as np
import pandas as pd

C = Path("data/energy_cache")
OIL = Path("data/oil_tanks")
REPORT = Path("reports/energy_combo.md")
COSTS = {"Futures (0.05%)": 0.0005, "0.5%": 0.005, "UK retail spread bet (2.5%)": 0.025}
SPLITS = {"gas": ("2021-04-01", "2024-01-01"), "crude": ("2016-01-01", "2023-01-01")}
SIGNS = {"rev": 1, "gsurp": -1, "gdev": 1, "csurp": -1, "ksurp": -1, "radar": -1, "carry": 1, "mom": 1}
FEATURES = {"gas": ["rev", "gsurp", "gdev", "carry", "mom"],
            "crude": ["csurp", "ksurp", "radar", "carry", "mom"]}
RIDGE = 5.0  # penalty in units of training weeks' z-scored inputs


def px(name):
    return pd.read_csv(C / f"px_{name}.csv", index_col=0, parse_dates=True)["adj"].dropna()


def fridays(prices):
    """Last trading day of each calendar week, labelled by that week's Friday."""
    s = prices.groupby(prices.index.to_period("W-FRI")).tail(1)
    return pd.Series(s.index, index=s.index.to_period("W-FRI").end_time.normalize())


def weekly_from_daily(daily, decision, lo=-6, hi=-1):
    """Mean of a daily series over [decision+lo, decision+hi] days for each decision date."""
    out = {}
    for f, d in decision.items():
        w = daily[(daily.index >= d + pd.Timedelta(days=lo)) & (daily.index <= d + pd.Timedelta(days=hi))]
        out[f] = w.mean() if len(w) else np.nan
    return pd.Series(out)


def latest_before(series, decision, max_age_days=7):
    """Most recent value released on or before each decision date (series indexed by release date)."""
    s = series.dropna().sort_index()
    out = {}
    for f, d in decision.items():
        w = s[(s.index <= d) & (s.index > d - pd.Timedelta(days=max_age_days))]
        out[f] = w.iloc[-1] if len(w) else np.nan
    return pd.Series(out)


def seasonal_surprise(stocks):
    """Weekly change minus the mean change in the same week of the previous five years (earlier data only)."""
    chg = stocks.diff()
    lags = pd.concat([chg.shift(52 * k) for k in range(1, 6)], axis=1)
    return chg - lags.mean(axis=1).where(lags.notna().sum(axis=1) >= 3)


def gas_inputs(decision):
    from edge.energy import study
    d = study.load()
    sig = study.build_signals(d)
    fsig = study.forecast_signals(d)
    X = pd.DataFrame(index=decision.index)
    if "R" in fsig:
        X["rev"] = weekly_from_daily(fsig["R"], decision, -6, -1)  # Sat..Thu: known well before Friday close
    ex = d["storage_model"]["surprise"].dropna()
    ex.index = [t + pd.Timedelta(days=6) for t in ex.index]  # released the Thursday after the week
    X["gsurp"] = latest_before(ex, decision)
    X["gdev"] = latest_before(sig["D"], decision)
    return X


def crude_inputs(decision, fit_end):
    def load(f):
        return pd.read_csv(OIL / f, parse_dates=["date"]).set_index("date")["stocks_kbbl"] / 1000.0
    X = pd.DataFrame(index=decision.index)
    for name, f in (("csurp", "us_crude_weekly.csv"), ("ksurp", "cushing_weekly.csv")):
        s = seasonal_surprise(load(f))
        s.index = s.index + pd.Timedelta(days=5)  # released Wednesday after the Friday snapshot
        X[name] = latest_before(s, decision)
    X["radar"] = radar_change(decision, fit_end)
    return X


def radar_change(decision, fit_end):
    """Mean over hubs of (index over last 28 days) minus (index 28-56 days before), each hub scaled."""
    from edge import oil_tanks_global as og
    per_hub = []
    for hub in og.HUB_NAMES:
        df = og.load_hub(hub)
        if df is None:
            continue
        ix, _ = og.fill_index(df, fit_end=fit_end)
        s = ix.set_index("dt")["index"].sort_index()
        a = weekly_from_daily(s, decision, -27, 0)
        b = weekly_from_daily(s, decision, -55, -28)
        ch = a - b
        sd = ch[ch.index < pd.Timestamp(fit_end)].std()
        per_hub.append(ch / sd if sd and np.isfinite(sd) else ch * np.nan)
    return pd.concat(per_hub, axis=1).mean(axis=1) if per_hub else pd.Series(np.nan, index=decision.index)


def market_inputs(front, strip, decision):
    lf, ls = np.log(front), np.log(strip)
    X = pd.DataFrame(index=decision.index)
    X["carry"] = [(lf.diff(20) - ls.diff(20)).asof(d) for d in decision]
    X["mom"] = [lf.diff(20).asof(d) for d in decision]
    return X


def next_week_return(front, decision):
    p = front.reindex(decision.values).to_numpy()
    r = pd.Series(np.log(p), index=decision.index).diff().shift(-1)
    return r


def zscore(X, train):
    mu, sd = X[train].mean(), X[train].std()
    return (X - mu) / sd


def ridge_fit(X, y, lam):
    Xm = np.column_stack([np.ones(len(X)), X])
    pen = lam * np.eye(Xm.shape[1])
    pen[0, 0] = 0
    return np.linalg.solve(Xm.T @ Xm + pen, Xm.T @ y)


def pnl(pos, ret, cost):
    trades = pos.diff().abs().fillna(pos.abs()) / 2
    return pos * ret - trades * cost


def perf(p):
    p = p.dropna()
    if len(p) < 20:
        return {"weeks": len(p), "ann": np.nan, "t": np.nan, "sharpe": np.nan}
    return {"weeks": len(p), "ann": float(p.mean() * 52), "t": float(p.mean() / p.std() * np.sqrt(len(p))),
            "sharpe": float(p.mean() / p.std() * np.sqrt(52))}


def run_asset(asset, X, ret):
    start, split = SPLITS[asset]
    feats = [f for f in FEATURES[asset] if f in X and X[f].notna().any()]
    X = X[feats]
    keep = (X.index >= start) & ret.notna()
    X, y = X[keep], ret[keep]
    train = X.index < split
    Z = zscore(X, train).fillna(0.0).clip(-4, 4)
    out = {"features": feats, "train_weeks": int(train.sum()), "test_weeks": int((~train).sum())}
    # each input on its own (fixed sign), hold-out rank correlation with next week's return
    single = {}
    for f in feats:
        a = (SIGNS[f] * Z[f])[~train]
        single[f] = {"ic_train": float((SIGNS[f] * Z[f])[train].corr(y[train], method="spearman")),
                     "ic_test": float(a.corr(y[~train], method="spearman"))}
    out["single"] = single
    scores = {"signs": (Z * pd.Series(SIGNS)[feats]).sum(axis=1)}
    b = ridge_fit(Z[train].to_numpy(), y[train].to_numpy(), RIDGE * 1.0)
    scores["ridge"] = pd.Series(np.column_stack([np.ones(len(Z)), Z.to_numpy()]) @ b, index=Z.index)
    out["ridge_coefs"] = dict(zip(feats, b[1:]))
    res = {}
    for name, sc in scores.items():
        pos = np.sign(sc)
        r = {"ic_test": float(sc[~train].corr(y[~train], method="spearman")),
             "hit_test": float((np.sign(sc[~train]) == np.sign(y[~train])).mean()),
             "gross_train": perf(pnl(pos, y, 0.0)[train]), "gross_test": perf(pnl(pos, y, 0.0)[~train])}
        for k, c in COSTS.items():
            r[k] = perf(pnl(pos, y, c)[~train])
        r["buy_hold_test"] = perf(y[~train])
        res[name] = r
    out["models"] = res
    return out


def analyse():
    results = {}
    for asset, (front, strip) in (("gas", ("UNG", "UNL")), ("crude", ("USO", "USL"))):
        f, s = px(front), px(strip)
        dec = fridays(f)
        dec = dec[dec.index >= SPLITS[asset][0]]
        X = gas_inputs(dec) if asset == "gas" else crude_inputs(dec, SPLITS[asset][1])
        X = X.join(market_inputs(f, s, dec))
        results[asset] = run_asset(asset, X, next_week_return(f, dec))
    return results


def verdict(o):
    best = []
    for asset, r in o.items():
        for m, v in r["models"].items():
            fut = v["Futures (0.05%)"]
            if fut.get("t", 0) > 2 and v["ic_test"] > 0:
                best.append(f"{asset} {m}")
    if best:
        return ("Possible edge at futures costs (" + ", ".join(best) + "): worth a paper forward test, "
                "still not at UK spread-bet costs.")
    return "No edge: the combined model does not beat chance on the hold-out, even at futures-level costs."


def fmt(x, d=2, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "n/a"
    return f"{100 * x:.{d}f}%" if pct else f"{x:.{d}f}"


NAMES = {"rev": "Weather-forecast revision", "gsurp": "Gas storage surprise", "gdev": "Gas storage vs 5-year avg",
         "csurp": "US crude stock surprise", "ksurp": "Cushing stock surprise", "radar": "Radar storage index change",
         "carry": "Curve carry (front vs 12-month fund)", "mom": "20-day trend"}


def write_report(o, path=REPORT):
    L = ["# Combined energy model at futures-level costs", "",
         f"**Verdict: {verdict(o)}**", "",
         "Every input from the earlier studies that might matter, combined into one weekly long/short call on "
         "natural gas (UNG) and crude oil (USO), decided at the Friday close and held a week. Inputs use only "
         "what was public by then. Two combinations, both fixed before the hold-out: an equal-weight sum with "
         "the signs economics predicts (no fitting), and a ridge regression fitted on the training years. "
         "Hold-out: gas 2024 onwards (trained Apr 2021-2023, the forecast archive starts in 2021), crude 2023 "
         "onwards (trained 2016-2022).", ""]
    for asset, lab in (("gas", "Natural gas (UNG)"), ("crude", "Crude oil (USO)")):
        r = o[asset]
        L += [f"## {lab}", "",
              f"Training weeks: {r['train_weeks']}, hold-out weeks: {r['test_weeks']}.", "",
              "| Model | Hold-out rank corr | Direction right | Gross a year (t) | Net, futures 0.05% (t) | Net, 0.5% | Net, UK retail 2.5% |",
              "|---|---|---|---|---|---|---|"]
        for m, v in r["models"].items():
            g, f0, f1, f2 = v["gross_test"], v["Futures (0.05%)"], v["0.5%"], v["UK retail spread bet (2.5%)"]
            L.append(f"| {'Fixed signs, equal weight' if m == 'signs' else 'Ridge, fitted on training'} | "
                     f"{fmt(v['ic_test'])} | {fmt(v['hit_test'], 0, True)} | {fmt(g['ann'], 1, True)} ({fmt(g['t'], 1)}) | "
                     f"{fmt(f0['ann'], 1, True)} ({fmt(f0['t'], 1)}) | {fmt(f1['ann'], 1, True)} | {fmt(f2['ann'], 1, True)} |")
        bh = r["models"]["signs"]["buy_hold_test"]
        L += ["", f"Buy and hold over the same hold-out: {fmt(bh['ann'], 1, True)} a year.", "",
              "Each input alone (sign fixed in advance), rank correlation with next week's return:", "",
              "| Input | Training | Hold-out | Ridge weight |", "|---|---|---|---|"]
        for f, s in r["single"].items():
            L.append(f"| {NAMES[f]} | {fmt(s['ic_train'])} | {fmt(s['ic_test'])} | {fmt(r['ridge_coefs'][f], 4)} |")
        L.append("")
    L += ["## Reading it", "",
          "- With about 150 hold-out weeks, a rank correlation needs to be above roughly 0.16 to stand out from "
          "noise, and a strategy t-stat above 2.",
          "- Futures-level costs remove the cost problem: at 0.05% a round trip, weekly trading costs at most "
          "about 2.6% a year. Whatever is left is the signal itself.",
          "- UK spread-bet costs (2.5% a round trip) cost far more than any of these signals can earn on a weekly "
          "trade; this only becomes possible with a futures account.",
          "",
          "Data: EIA (crude, Cushing and gas storage), archived GFS forecasts (Open-Meteo), Sentinel-1 radar "
          "index (reports/oil_tank_global.md), UNG, UNL, USO, USL prices (Yahoo). Code: edge/energy_combo.py "
          "(`python run.py energy-combo`)."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n")
    return path


def main():
    o = analyse()
    p = write_report(o)
    print(p.read_text())
    return 0
