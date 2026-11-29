"""Cushing oil tanks from every free satellite source, combined, then traded.

Retest of edge/oil_tanks.py (Sentinel-2 only, whole-scene cloud filter, no edge). This version:
- uses Sentinel-2 (both tiles), Landsat 7/8/9 and Sentinel-1 radar (scripts/oil_tanks_multi_fetch.py),
- keeps a tank reading whenever that tank is clear, even if the rest of the scene is cloudy,
- models each tank's reading against sun height, sun direction (optical) or season (radar),
- turns every reading into a Cushing stocks estimate, calibrates each sensor, and combines them,
- then asks the trading question: before EIA publishes on Wednesday, does the combined image
  estimate call the week's Cushing change, and does that pay on WTI or the WTI-Brent spread
  after UK retail costs?

Periods: tanks and per-tank fits on 2016-2020, sensor calibration and method choice on 2021-2022,
judged on 2023 onwards, which nothing above saw.

Inputs, all committed so this runs offline:
- data/oil_tanks/multi/{s2,landsat,s1}.csv.gz: per-image, per-tank readings.
- data/oil_tanks/cushing_weekly.csv: EIA weekly Cushing crude stocks (thousand bbl, Fridays).
- data/oil_tanks/spot_daily.csv: EIA daily WTI Cushing and Brent spot prices.
"""
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path("data/oil_tanks")
REPORT = Path("reports/oil_tank_multisource.md")
TRAIN_END, VALID_END = "20210101", "20230101"
PICK_T = 3.0
SR_SPLIT = "20240101"  # super-resolution comparison only (few early scenes were upscaled)
WINDOW = (-3, 4)  # readings from Tuesday before to Tuesday after the Friday EIA snapshot
COSTS = {"UK retail spread (2.5% round trip)": 0.025, "Low-cost spread bet (0.1% round trip)": 0.001}

# feature name -> (file, column prefix, model kind, expected sign of the fill effect or 0 = any)
FEATURES = {
    "S2 shadow share": ("s2", "t", "optical", -1),
    "S2 roof brightness": ("s2", "m", "optical", +1),
    "Landsat roof brightness": ("landsat", "m", "optical", +1),
    "S1 radar mean": ("s1", "v", "radar", 0),
    "S1 radar peak": ("s1", "x", "radar", 0),
    "S1 radar cross-pol": ("s1", "h", "radar", 0),
    "S2 super-res shadow share": ("s2sr", "t", "optical", -1),
    "S2 super-res brightness": ("s2sr", "m", "optical", +1),
}
SR_FEATURES = {"S2 super-res shadow share", "S2 super-res brightness"}
RADAR = {"S1 radar mean", "S1 radar peak", "S1 radar cross-pol"}


def ols(y, X):
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    r = y - X @ b
    dof = max(len(y) - X.shape[1], 1)
    sig2 = (r ** 2).sum() / dof
    se = np.sqrt(np.clip(np.diag(sig2 * np.linalg.pinv(X.T @ X)), 0, None))
    return b, b / np.where(se > 0, se, np.nan), np.sqrt(sig2)


def load_eia():
    e = pd.read_csv(DATA / "cushing_weekly.csv", parse_dates=["date"]).set_index("date")["stocks_kbbl"] / 1000.0
    return e, e.resample("D").interpolate()


def load_readings(name, daily):
    df = pd.read_csv(DATA / "multi" / f"{name}.csv.gz", dtype={"date": str}).copy()
    df["dt"] = pd.to_datetime(df["date"], format="%Y%m%d")
    df["stocks"] = df["dt"].map(daily)
    return df.dropna(subset=["stocks"]).sort_values("dt").reset_index(drop=True)


def base_design(df, kind):
    """Columns that explain a reading without stocks. Last column of the full design is the fill term."""
    n = len(df)
    if kind == "optical":
        cot = 1.0 / np.tan(np.radians(df["sun_el"].to_numpy()))
        az = np.radians(df["sun_az"].to_numpy() - 155.0)
        cols = [np.ones(n), cot, cot ** 2, np.sin(az), np.sin(az) * cot]
        if "platform" in df:  # Landsat 7 drifted to an earlier pass; let each satellite have its own level
            for p in ("landsat-7", "landsat-9"):
                cols.append((df["platform"] == p).to_numpy(float))
        return np.column_stack(cols), cot
    doy = 2 * np.pi * df["dt"].dt.dayofyear.to_numpy() / 365.25
    return np.column_stack([np.ones(n), np.sin(doy), np.cos(doy)]), np.ones(n)


def tank_estimates(df, prefix, kind, sign, train_end=TRAIN_END, min_obs=30):
    """Fit each tank on training years; return per-image stocks estimate from the picked tanks."""
    X0, scale = base_design(df, kind)
    fill = scale * df["stocks"].to_numpy()
    X = np.column_stack([X0, fill])
    train = (df["date"] < train_end).to_numpy()
    cols = [c for c in df.columns if c.startswith(prefix) and c[len(prefix):].isdigit()]
    num = np.zeros(len(df))
    den = np.zeros(len(df))
    picked = 0
    for c in cols:
        y = df[c].to_numpy(float)
        ok = train & np.isfinite(y)
        if ok.sum() < min_obs or np.nanstd(y[ok]) == 0:
            continue
        b, t, sig = ols(y[ok], X[ok])
        tk = t[-1]
        if not np.isfinite(tk) or abs(tk) < PICK_T or (sign and np.sign(tk) != sign):
            continue
        picked += 1
        slope = b[-1] * scale
        est = (y - X0 @ b[:-1]) / slope
        w = (slope / sig) ** 2  # inverse variance of this tank's stocks estimate
        good = np.isfinite(est)
        num[good] += w[good] * est[good]
        den[good] += w[good]
    out = pd.DataFrame({"dt": df["dt"], "stocks": df["stocks"],
                        "raw": np.where(den > 0, num / np.where(den > 0, den, 1), np.nan),
                        "n_info": den})
    return out.dropna(subset=["raw"]), picked, len(cols)


def calibrate(est, start=TRAIN_END, end=VALID_END):
    """Map raw estimates to stocks with the validation years; return calibrated frame and error sd."""
    v = (est["dt"] >= start) & (est["dt"] < end)
    if v.sum() < 10:
        return None, np.nan
    b = np.polyfit(est.loc[v, "raw"], est.loc[v, "stocks"], 1)
    est = est.assign(est=np.polyval(b, est["raw"]))
    err = (est["est"] - est["stocks"])[v]
    return est, float(err.std())


def sensor_stats(est, valid_end=VALID_END):
    out = {}
    for name, m in (("valid", (est["dt"] >= TRAIN_END) & (est["dt"] < valid_end)), ("test", est["dt"] >= valid_end)):
        e = est[m]
        out[f"{name}_n"] = len(e)
        out[f"{name}_corr"] = e[["est", "stocks"]].corr().iloc[0, 1] if len(e) > 3 else np.nan
        out[f"{name}_err"] = (e["est"] - e["stocks"]).std() if len(e) > 3 else np.nan
    return out


def weekly(obs, eia):
    """Per EIA week: weighted image estimates around the Friday, and the change forecasts.

    obs: rows of (dt, est, var) from all sensors. Only readings up to the Tuesday after the
    Friday are used, so each forecast exists before EIA publishes on Wednesday.
    Two forecasts of the week's change:
      level  - image estimate of this week minus last week's published EIA number, shrunk by
               how noisy the estimate is (a one-step Kalman update from last week's truth);
      diff   - image estimate this week minus image estimate last week (slow biases cancel).
    """
    rows = []
    hist = eia[eia.index < TRAIN_END].diff().dropna()
    q = hist.var() if len(hist) > 10 else eia.diff().var()  # typical weekly move, from training years
    for f in eia.index[1:]:
        w0 = obs[(obs.dt >= f + pd.Timedelta(days=WINDOW[0])) & (obs.dt <= f + pd.Timedelta(days=WINDOW[1]))]
        w1 = obs[(obs.dt >= f + pd.Timedelta(days=WINDOW[0] - 7)) & (obs.dt <= f + pd.Timedelta(days=WINDOW[1] - 7))]
        prev = eia.get(f - pd.Timedelta(days=7))
        if prev is None or np.isnan(prev):
            continue
        r = {"date": f, "actual": eia[f], "prev": prev, "n_obs": len(w0)}
        if len(w0):
            wt = 1 / w0["var"]
            lvl, lvar = (w0["est"] * wt).sum() / wt.sum(), 1 / wt.sum()
            gain = q / (q + lvar)
            r["level_chg"] = gain * (lvl - prev)
            r["level_var"] = lvar
            if len(w1):
                wt1 = 1 / w1["var"]
                r["diff_chg"] = lvl - (w1["est"] * wt1).sum() / wt1.sum()
        rows.append(r)
    w = pd.DataFrame(rows).set_index("date")
    w["chg"] = w["actual"] - w["prev"]
    return w


def forecast_stats(w, col):
    out = {}
    for name, m in (("valid", (w.index >= TRAIN_END) & (w.index < VALID_END)), ("test", w.index >= VALID_END)):
        d = w.loc[m, [col, "chg"]].dropna()
        d = d[d[col] != 0]
        out[f"{name}_weeks"] = len(d)
        out[f"{name}_corr"] = d.corr().iloc[0, 1] if len(d) > 3 else np.nan
        out[f"{name}_hit"] = float((np.sign(d[col]) == np.sign(d["chg"])).mean()) if len(d) else np.nan
        out[f"{name}_mae"] = float((d[col] - d["chg"]).abs().mean()) if len(d) else np.nan
        out[f"{name}_mae_zero"] = float(d["chg"].abs().mean()) if len(d) else np.nan
    return out


def release_returns(eia_index):
    """Close-to-close return over the EIA release day (Wednesday after the Friday, or next trading day)."""
    p = pd.read_csv(DATA / "spot_daily.csv", parse_dates=["date"]).set_index("date").dropna()
    p = p[(p > 0).all(axis=1)]
    lr = np.log(p).diff().dropna()
    rows = {}
    for f in eia_index:
        rel = lr.index[lr.index >= f + pd.Timedelta(days=5)]
        if len(rel) and rel[0] <= f + pd.Timedelta(days=7):
            d = rel[0]
            rows[f] = {"wti": lr.at[d, "wti"], "spread": lr.at[d, "wti"] - lr.at[d, "brent"]}
    return pd.DataFrame(rows).T


def trade(signal, ret, cost, legs=1):
    """Short when the forecast says build (bearish), long on a draw. Returns per-week net P&L."""
    pos = -np.sign(signal)
    pnl = pos * ret - (pos != 0) * cost * legs
    return pnl


def perf(pnl):
    pnl = pnl.dropna()
    if len(pnl) < 5:
        return dict(weeks=len(pnl), ann=np.nan, t=np.nan)
    return dict(weeks=len(pnl), ann=float(pnl.mean() * 52), t=float(pnl.mean() / pnl.std() * np.sqrt(len(pnl))))


def sr_compare(daily):
    """Original vs super-resolved Sentinel-2 on exactly the same scenes, same tank-picking rule.

    Few early scenes were upscaled, so this uses its own split: tanks picked and calibrated on
    scenes before SR_SPLIT, judged on the scenes after it.
    """
    if not (DATA / "multi" / "s2sr.csv.gz").exists():
        return {}
    sr = load_readings("s2sr", daily)
    orig = load_readings("s2", daily)
    orig = orig[orig["date"].isin(set(sr["date"]))].reset_index(drop=True)
    out = {"scenes": len(sr)}
    for tag, df in (("original", orig), ("super-res", sr)):
        for prefix, kind_sign in (("t", -1), ("m", +1)):
            est, picked, n = tank_estimates(df, prefix, "optical", kind_sign, train_end=SR_SPLIT, min_obs=25)
            cal, err = calibrate(est, "2000-01-01", SR_SPLIT) if len(est) else (None, np.nan)
            st = sensor_stats(cal, SR_SPLIT) if cal is not None else {}
            out[(tag, prefix)] = {"picked": picked, **st}
    cpath = DATA / "multi" / "s2sr_consistency.csv.gz"
    if cpath.exists():
        c = pd.read_csv(cpath)
        out["consistency"] = {"median_rel_err": float(c["median_rel_err"].median()),
                              "p90_rel_err": float(c["p90_rel_err"].median()),
                              "share_tanks_over_10pct": float(c["share_tanks_over_10pct"].mean())}
    return out


def analyse():
    eia, daily = load_eia()
    sensors, combined = {}, []
    for label, (file, prefix, kind, sign) in FEATURES.items():
        if label in SR_FEATURES:  # too few early scenes for the main split; see sr_compare
            continue
        path = DATA / "multi" / f"{file}.csv.gz"
        if not path.exists():
            continue
        df = load_readings(file, daily)
        est, picked, n = tank_estimates(df, prefix, kind, sign)
        cal, err = calibrate(est) if len(est) else (None, np.nan)
        info = {"images": len(df), "tanks": n, "picked": picked}
        if cal is not None and np.isfinite(err):
            info.update(sensor_stats(cal))
            cal["var"] = err ** 2
            cal["sensor"] = label
            combined.append(cal[["dt", "est", "var", "sensor"]])
        sensors[label] = info

    # Pre-set rule: combine sources that tracked stocks in 2021-22 (corr > 0.2). Super-resolved images
    # cover only half the scenes, so they are judged on their own, not combined.
    keep = [s for s, i in sensors.items() if i.get("valid_corr", 0) > 0.2 and s not in SR_FEATURES]
    by = {c["sensor"].iat[0]: c for c in combined}
    combos = {"rule": keep, "radar": [s for s in RADAR if s in by]}
    w, fc = {}, {}
    for name, members in combos.items():
        if not members:
            continue
        w[name] = weekly(pd.concat([by[s] for s in members]), eia)
        fc[name] = {col: forecast_stats(w[name], col) for col in ("level_chg", "diff_chg")}
    best = max(fc["rule"], key=lambda c: np.nan_to_num(fc["rule"][c]["valid_corr"], nan=-1)) if "rule" in fc else None

    # Market reaction: what would perfect knowledge of the Cushing change have earned?
    rr = release_returns(eia.index)
    chg = eia.diff().rename("chg")
    m = rr.join(chg, how="inner")
    m = m[m.index >= "2016-01-01"]
    oracle = {}
    for asset in ("wti", "spread"):
        c = m[["chg", asset]].corr().iloc[0, 1]
        legs = 2 if asset == "spread" else 1
        oracle[asset] = {"corr": c, **{k: perf(trade(m["chg"], m[asset], v, legs)) for k, v in COSTS.items()},
                         "gross": perf(trade(m["chg"], m[asset], 0.0)),
                         "gross_reverse": perf(trade(-m["chg"], m[asset], 0.0))}

    results = {}
    test = rr.index >= VALID_END
    for name in w:
        if not best:
            break
        sig = w[name][best].reindex(rr.index)
        results[name] = {}
        for asset in ("wti", "spread"):
            legs = 2 if asset == "spread" else 1
            res = {"gross": perf(trade(sig[test], rr.loc[test, asset], 0.0))}
            for k, v in COSTS.items():
                res[k] = perf(trade(sig[test], rr.loc[test, asset], v, legs))
            results[name][asset] = res
    sr = sr_compare(daily)
    w = w.get("rule", pd.DataFrame())
    coverage = {
        "weeks_test": int((w.index >= VALID_END).sum()) if len(w) else 0,
        "weeks_with_obs_test": int(((w.index >= VALID_END) & (w["n_obs"] > 0)).sum()) if len(w) else 0,
        "obs_per_week_test": float(w.loc[w.index >= VALID_END, "n_obs"].mean()) if len(w) else 0,
    }
    return dict(sensors=sensors, keep=keep, forecast=fc, best=best, oracle=oracle, results=results,
                coverage=coverage, sr=sr, weekly_move_sd=float(eia.diff().std()), weekly=w)


def verdict(o):
    f = o["forecast"].get("rule", {}).get(o["best"], {}) if o["best"] else {}
    r = o["results"].get("rule", {}).get("wti", {}).get("Low-cost spread bet (0.1% round trip)", {})
    radar = [o["sensors"][s].get("test_corr", 0) for s in RADAR if s in o["sensors"]]
    seen = (" Radar does now see Cushing stock levels (hold-out correlation about "
            f"{max(radar):.2f}), a real step up on the optical study, but not precisely enough for weekly calls."
            if radar and max(radar) > 0.5 else "")
    if not f or not (f.get("test_corr", 0) > 0.3):
        return "No edge: combining every free source still does not call the weekly Cushing change." + seen
    if not (r.get("t", 0) > 2):
        return "No tradeable edge: the images see some of the weekly change, but it does not pay on oil prices." + seen
    return "Possible edge: worth a forward test before any money."


def fmt(x, d=2, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "n/a"
    return f"{100 * x:.{d}f}%" if pct else f"{x:.{d}f}"


def write_report(o, path=REPORT):
    L = ["# Cushing oil tanks from every free satellite source, combined",
         "",
         f"**Verdict: {verdict(o)}**",
         "",
         "Retest of the Sentinel-2 study (reports/oil_tank_satellite.md). This time each tank gets every "
         "free look we can find: Sentinel-2 from both tiles, Landsat 7, 8 and 9, and Sentinel-1 radar, which "
         "sees through cloud and does not need the sun. A tank reading is kept whenever that tank is clear, "
         "even if the rest of the scene is cloudy. Optical readings are corrected for sun height and sun "
         "direction (and which Landsat satellite), radar for season. Tanks and fits use 2016-2020, "
         "calibration and method choice 2021-2022, and everything marked hold-out is 2023 onwards.",
         "",
         "## Each source on its own",
         "",
         "Each reading is turned into a Cushing stocks estimate (million barrels) and compared with EIA.",
         "",
         "| Source | Images | Tanks used | Hold-out readings | Hold-out corr with stocks | Hold-out error sd (m bbl) |",
         "|---|---|---|---|---|---|"]
    for s, i in o["sensors"].items():
        L.append(f"| {s} | {i['images']} | {i['picked']} of {i['tanks']} | {i.get('test_n', 0)} | "
                 f"{fmt(i.get('test_corr'))} | {fmt(i.get('test_err'), 1)} |")
    c = o["coverage"]
    L += ["",
          f"For scale: the first study's Sentinel-2 estimate missed by 14.0m bbl (sd) with correlation 0.14. "
          f"A typical EIA weekly move is {fmt(o['weekly_move_sd'], 1)}m bbl.",
          "",
          "## Calling the weekly change before EIA publishes",
          "",
          f"Combined (pre-set rule, sources with 2021-22 correlation above 0.2): {', '.join(o['keep']) or 'none'}. "
          f"Hold-out weeks with at least one reading: {c['weeks_with_obs_test']} of {c['weeks_test']}, "
          f"{fmt(c['obs_per_week_test'], 1)} readings a week on average. Radar only is shown too, but that "
          "choice was made after seeing the hold-out, so treat it as a best case.",
          "",
          "| Sources | Forecast | Weeks (hold-out) | Corr with actual change | Direction right | Mean miss (m bbl) | Miss if you guess no change |",
          "|---|---|---|---|---|---|---|"]
    names = {"level_chg": "Image level vs last EIA number", "diff_chg": "Image this week vs image last week"}
    combo_names = {"rule": "Combined", "radar": "Radar only"}
    for combo, fcs in o["forecast"].items():
        for col, f in fcs.items():
            L.append(f"| {combo_names[combo]} | {names[col]}{' (picked on 2021-22)' if col == o['best'] else ''} | "
                     f"{f['test_weeks']} | {fmt(f['test_corr'])} | {fmt(f['test_hit'], 0, True)} | "
                     f"{fmt(f['test_mae'])} | {fmt(f['test_mae_zero'])} |")
    lo, hi = list(COSTS)[1], list(COSTS)[0]
    L += ["",
          "## Would it pay?",
          "",
          "Trade: on the EIA release day (Tuesday close to Wednesday close), short WTI if the images say "
          "Cushing built, long if it drew. The spread version trades WTI against Brent (two legs, double cost).",
          "",
          "| | Corr of Cushing change with release-day return | Gross a year | Net, low cost (0.1%) | Net, UK retail (2.5%) |",
          "|---|---|---|---|---|"]
    for a, lab in (("wti", "WTI"), ("spread", "WTI minus Brent")):
        r = o["oracle"][a]
        L.append(f"| {lab}, perfect foresight 2016-26 | {fmt(r['corr'])} | {fmt(r['gross']['ann'], 1, True)} "
                 f"(t {fmt(r['gross']['t'], 1)}); other way round {fmt(r['gross_reverse']['ann'], 1, True)} | "
                 f"{fmt(r[lo]['ann'], 1, True)} | {fmt(r[hi]['ann'], 1, True)} |")
    for combo in o["results"]:
        for a, lab in (("wti", "WTI"), ("spread", "WTI minus Brent")):
            r = o["results"][combo][a]
            L.append(f"| {lab}, {combo_names[combo].lower()} image forecast, hold-out | | "
                     f"{fmt(r['gross']['ann'], 1, True)} (t {fmt(r['gross']['t'], 1)}) | "
                     f"{fmt(r[lo]['ann'], 1, True)} (t {fmt(r[lo]['t'], 1)}) | {fmt(r[hi]['ann'], 1, True)} |")
    sr = o.get("sr") or {}
    if sr:
        L += ["",
              "## Super-resolution experiment",
              "",
              f"A random half of the usable Sentinel-2 scenes ({sr['scenes']}) were upscaled from 10 m to 2.5 m "
              "with SEN2SRLite (ESA OpenSR, open weights), then read exactly like the originals. Same scenes, "
              f"same tank-picking rule, so any difference is the upscaler. Tanks picked and calibrated on scenes "
              f"before {SR_SPLIT[:4]}, judged on {SR_SPLIT[:4]} onwards.",
              "",
              "| Reading | Version | Tanks used | Hold-out corr with stocks | Hold-out error sd (m bbl) |",
              "|---|---|---|---|---|"]
        for prefix, lab in (("t", "Shadow share"), ("m", "Roof brightness")):
            for tag in ("original", "super-res"):
                i = sr.get((tag, prefix), {})
                L.append(f"| {lab} | {tag} | {i.get('picked', 0)} | {fmt(i.get('test_corr'))} | {fmt(i.get('test_err'), 1)} |")
        cons = sr.get("consistency")
        if cons:
            L += ["",
                  "Invented-detail check: each 2.5 m output was shrunk back to 10 m and compared with what the "
                  f"satellite recorded. The median tank differs by only {fmt(cons['median_rel_err'], 1, True)} and "
                  f"{fmt(cons['share_tanks_over_10pct'], 2, True)} of tank readings differ by more than 10%. "
                  "That is by design: the model is built so its output averages back to the input. So whatever it "
                  "adds lives entirely inside each 10 m pixel, which is exactly where a roof shadow sits and "
                  "exactly what no check can verify. The overlay pictures (reports/oil_tank_pics/) show what it "
                  "adds: crisper tank edges (red and cyan rims) and smooth rings on the roofs, the look of a tank "
                  "learned from training images rather than new information about this tank's fill."]
    L += ["",
          "## Reading it",
          "",
          "- More looks per tank help coverage: cloud no longer wipes out whole weeks, and radar adds a "
          "reading every 6-12 days whatever the weather.",
          "- Radar is the real improvement. A floating roof changes how the radar bounces between roof and tank "
          "wall, so backscatter tracks fill with no sun or cloud problems. It gets the level to within a few "
          "million barrels, against 14m before.",
          "- But a few million barrels is still two to three times a normal weekly move, and passes are 6-12 "
          "days apart, so it cannot call this week's number reliably.",
          "- Optical (Sentinel-2, Landsat) stays too coarse: at 10-30 m a roof shadow is a pixel or two, and "
          "upscaling cannot add information the satellite never recorded.",
          "- Even perfect advance knowledge of the Cushing number barely moves WTI on release day: traders "
          "watch the national number, and private Cushing surveys (Monday) and API (Tuesday) come out first.",
          "- UK retail costs of 2-3% a round trip are many times a typical release-day move, so a weekly oil "
          "trade cannot survive them whatever the signal.",
          "",
          "Data: Microsoft Planetary Computer (Sentinel-2 L2A, Landsat C2 L2, Sentinel-1 RTC), EIA series "
          "W_EPC0_SAX_YCUOK_MBBL, RWTC, RBRTE. Rebuild readings with `python scripts/oil_tanks_multi_fetch.py` "
          "and the upscaled set with `python scripts/oil_tanks_sr.py`.",
          ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n")
    return path


def main():
    o = analyse()
    p = write_report(o)
    print(p.read_text())
    return 0
