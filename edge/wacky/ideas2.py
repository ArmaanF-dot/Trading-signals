"""Second batch of wacky combined alt-data ideas. Every signal is fixed in advance (no tuning on returns),
known on its index date, and tested with a strict date split via edge.wacky.harness.
Each function returns a list of result rows; DESCRIPTIONS documents the rule.
"""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H

C = core.C


def ghcn(group: str) -> pd.DataFrame:
    return pd.read_csv(C / f"ghcn_{group}.csv", index_col=0, parse_dates=True)


def station_mean(df: pd.DataFrame, var: str) -> pd.Series:
    cols = [c for c in df.columns if c.endswith("_" + var)]
    return df[cols].mean(axis=1, skipna=True)


def monthly_station_anom(df: pd.DataFrame, var: str, how: str = "sum", years: int = 10) -> pd.Series:
    """Per station: monthly total/mean minus the same month's mean over the previous `years` years, divided by
    that month's std; then averaged across stations. Months with <20 valid days per station are dropped."""
    out = []
    for c in [c for c in df.columns if c.endswith("_" + var)]:
        s = df[c]
        g = s.resample("ME")
        cnt = g.count()
        m = (g.sum() if how == "sum" else g.mean()).where(cnt >= 20)
        key = pd.Series(m.index.month, index=m.index)
        an = H.anomaly_same_period(m, key, years=years)
        sd = m.groupby(m.index.month).transform(lambda x: x.shift(1).rolling(years, min_periods=3).std())
        out.append(an / sd)
    return pd.concat(out, axis=1).mean(axis=1, skipna=True)


def weekly_anom(s: pd.Series, years: int = 10, log: bool = False) -> pd.Series:
    w = s.resample("W-FRI").sum(min_count=3)
    key = pd.Series(w.index.isocalendar().week.values, index=w.index)
    return H.anomaly_same_period(w, key, years=years, log=log)


def oni_by_month() -> pd.Series:
    o = pd.read_csv(C / "oni.csv")
    mid = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6, "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10, "OND": 11, "NDJ": 12}
    o["date"] = pd.to_datetime(dict(year=o["year"], month=o["seas"].map(mid), day=1)) + pd.offsets.MonthEnd(0)
    # a 3-month value centred on month m is published about 5-6 weeks after m ends: shift 2 months
    return o.set_index("date")["anom"].shift(2, freq="ME")


# ---------------------------------------------------------------- 1. cars
def cars() -> list[dict]:
    split = "2012-01-01"
    c = pd.read_csv(C / "nhtsa_complaints_daily.csv", dtype={"date": str})
    c["date"] = pd.to_datetime(c["date"], format="%Y%m%d", errors="coerce")
    r = pd.read_csv(C / "nhtsa_recalls.csv", dtype={"rcdate": str})
    r["date"] = pd.to_datetime(r["rcdate"], format="%Y%m%d", errors="coerce")
    spy = H.px("SPY")
    panel, targets = [], {}
    for t in ("GM", "F", "TM", "HMC", "STLA", "TSLA"):
        try:
            targets[t] = H.px(t)
        except FileNotFoundError:
            continue
        w = c[c["ticker"] == t].set_index("date")["complaints"].resample("W-FRI").sum()
        w = w[w.index >= "1996-01-01"]
        # bulk back-loads show up as single huge weeks; cap at 5x the trailing median
        med = w.shift(1).rolling(26, min_periods=8).median()
        z_c = np.log1p(w.clip(upper=5 * med)) - np.log1p(w.shift(1).rolling(26, min_periods=8).mean())
        units = r[r["ticker"] == t].set_index("date")["potaff"].resample("W-FRI").sum().reindex(w.index).fillna(0)
        z_r = np.log1p(units) - np.log1p(units.shift(1).rolling(52, min_periods=20).mean())
        df = pd.DataFrame({"zc": z_c, "zr": z_r}).dropna()
        df["s"] = H.zscore_is(df["zc"], split) + H.zscore_is(df["zr"], split)
        panel.append(pd.DataFrame({"date": df.index, "key": t, "s": df["s"].values}))
    panel = pd.concat(panel)
    return H.eval_panel("1 Car complaints spike + recall units -> automaker vs SPY", panel, targets, spy, split,
                        horizons=(5, 20), step_days=5, sign=-1)


# ---------------------------------------------------------------- 2. FAERS
def faers() -> list[dict]:
    split = "2016-01-01"
    f = pd.read_csv(C / "faers_monthly.csv", dtype={"month": str})
    f["m"] = pd.to_datetime(f["month"], format="%Y%m") + pd.offsets.MonthEnd(0)
    spy = H.px("SPY")
    panel, targets = [], {}
    for (drug, tic), g in f.groupby(["drug", "ticker"]):
        a = g[g["kind"] == "all"].set_index("m")["count"].asfreq("ME").fillna(0)
        d = g[g["kind"] == "death"].set_index("m")["count"].reindex(a.index).fillna(0)
        if a.sum() < 500:
            continue
        z_a = np.log1p(a) - np.log1p(a.shift(1).rolling(12, min_periods=6).mean())
        share = (d.rolling(3).sum() / a.rolling(3).sum().replace(0, np.nan))
        z_d = share - share.shift(3).rolling(12, min_periods=6).mean()
        df = pd.DataFrame({"za": z_a, "zd": z_d}).dropna()
        df = df[df.index >= "2005-01-01"]
        if len(df) < 24:
            continue
        df["s"] = H.zscore_is(df["za"], split) + H.zscore_is(df["zd"], split)
        # FAERS reaches the public in quarterly releases ~3 months after the quarter ends
        q_end = df.index.to_period("Q").to_timestamp(how="end").normalize()
        known = q_end + pd.Timedelta(days=90)
        try:
            targets[tic] = targets.get(tic) if tic in targets else H.px(tic)
        except FileNotFoundError:
            continue
        panel.append(pd.DataFrame({"date": known, "key": tic, "s": df["s"].values}))
    panel = pd.concat(panel)
    return H.eval_panel("2 Drug side-effect report spike + death share -> drug maker vs SPY", panel, targets, spy, split,
                        horizons=(20, 60), step_days=21, sign=-1)


# ---------------------------------------------------------------- 3. coffee frost + La Nina
def coffee() -> list[dict]:
    split = "2013-01-01"
    t = pd.read_csv(C / "coffee_tmin_isd.csv", index_col=0, parse_dates=True)
    tmin = t.mean(axis=1, skipna=True).where(t.notna().sum(axis=1) >= 2)
    winter = tmin[tmin.index.month.isin([6, 7, 8])].dropna()
    # synoptic readings miss the dawn minimum, so use a relative rule: the coldest 2% of in-sample winter days
    thr = winter[winter.index < split].quantile(0.02)
    frost = winter[winter <= thr].index
    oni = oni_by_month().reindex(pd.date_range("1995-01-31", "2027-01-31", freq="ME")).ffill()
    o = oni.reindex(frost + pd.offsets.MonthEnd(0)).values
    rows = H.eval_events("3a Brazil coffee-belt frost day -> coffee futures (long)", frost, H.px("KC=F"), None, split, (5, 20), sign=1)
    rows += H.eval_events("3b ...frost day in a La Nina year (ONI<0) -> coffee futures", frost[o < 0], H.px("KC=F"), None, split, (5, 20), sign=1)
    return rows


# ---------------------------------------------------------------- 4. orange juice freeze + hurricane
def oj() -> list[dict]:
    split = "2012-01-01"
    g = ghcn("florida")
    tmin = g[[c for c in g.columns if c.endswith("_TMIN")]].min(axis=1, skipna=True)
    freeze = tmin[(tmin <= -1.0) & tmin.index.month.isin([12, 1, 2])].index
    h = pd.read_csv(C / "hurdat_1970.csv", dtype={"date": str})
    fl = h[(h["wind"] >= 64) & h["lat"].between(25, 30.5) & h["lon"].between(-83.5, -80)]
    hur = pd.to_datetime(fl.groupby("sid")["date"].min())
    ev = pd.DatetimeIndex(sorted(set(freeze) | set(hur)))
    oj_ = H.px("OJ=F")
    rows = H.eval_events("4 Florida freeze or hurricane over citrus belt -> orange juice futures (long)", ev, oj_, None, split, (5, 20), sign=1)
    rows += H.eval_events("4a ...freezes only", freeze, oj_, None, split, (5, 20), sign=1)
    rows += H.eval_events("4b ...hurricanes only", hur, oj_, None, split, (5, 20), sign=1)
    return rows


# ---------------------------------------------------------------- 5. cocoa rain + heat
def cocoa() -> list[dict]:
    split = "2013-01-01"
    g = ghcn("cocoa")
    rain = monthly_station_anom(g, "PRCP", "sum")
    heat = monthly_station_anom(g, "TMAX", "mean")
    s = (-H.zscore_is(rain.dropna(), split)).add(H.zscore_is(heat.dropna(), split), fill_value=np.nan).dropna()
    s.index = s.index + pd.Timedelta(days=7)  # station data reaches GHCN within about a week
    return H.eval_signal("5 West Africa dry + hot month -> cocoa futures", s, H.px("CC=F"), None, split, (20, 60), step_days=21, sign=1)


# ---------------------------------------------------------------- 6. Mississippi low water at harvest
def river() -> list[dict]:
    split = "2010-01-01"
    q = pd.read_csv(C / "memphis_flow.csv", index_col=0, parse_dates=True).iloc[:, 0]
    w = q.resample("W-FRI").mean()
    key = pd.Series(w.index.isocalendar().week.values, index=w.index)
    an = H.anomaly_same_period(np.log(w), key)
    an = an[an.index.month.isin([8, 9, 10, 11])]
    low = -an  # low water = high signal
    spread = H.px("UNP")  # rail wins when barges are restricted
    ag = H.basket(["ADM", "BG"])
    return H.eval_signal("6 Low Mississippi at harvest -> rail (UNP) minus grain traders (ADM, BG)", low, spread, ag, split, (5, 20), sign=1)


# ---------------------------------------------------------------- 7. airline hubs snow + jet fuel
def airlines() -> list[dict]:
    split = "2012-01-01"
    g = ghcn("hubs")
    snow = station_mean(g, "SNOW")
    sz = weekly_anom(snow, log=True)
    sz = sz[sz.index.month.isin([11, 12, 1, 2, 3])]
    fuel = pd.read_csv(C / "fred_DJFUELUSGULF.csv", index_col=0, parse_dates=True).iloc[:, 0]
    fuel = pd.to_numeric(fuel, errors="coerce").dropna().resample("W-FRI").last()
    fz = np.log(fuel).diff(4)
    s = (H.zscore_is(sz.dropna(), split) + H.zscore_is(fz.reindex(sz.index).dropna(), split)).dropna()
    air = H.basket(["DAL", "UAL", "AAL", "LUV", "JBLU", "ALK"])
    return H.eval_signal("7 Snowstorms at hubs + jet fuel jump -> airlines vs SPY", s, air, H.px("SPY"), split, (5, 20), sign=-1)


# ---------------------------------------------------------------- 8. ski snow + warmth
def ski() -> list[dict]:
    split = "2011-01-01"
    g = ghcn("ski")
    snow = station_mean(g, "SNOW")
    tmax = station_mean(g, "TMAX")
    rows = []
    for d in pd.date_range("1997-11-30", "2026-03-31", freq="ME"):
        if d.month not in (11, 12, 1, 2):
            continue
        start = pd.Timestamp(d.year if d.month >= 11 else d.year - 1, 10, 1)
        def window(y):
            st = pd.Timestamp(y if d.month >= 11 else y - 1, 10, 1)
            en = st + (d - start)
            return st, en
        cur = snow.loc[start:d].sum()
        prev = [snow.loc[window(y)[0]:window(y)[1]].sum() for y in range(d.year - 10, d.year)]
        t_cur = tmax.loc[start:d].mean()
        t_prev = [tmax.loc[window(y)[0]:window(y)[1]].mean() for y in range(d.year - 10, d.year)]
        rows.append((d, np.log1p(cur) - np.mean(np.log1p(prev)), t_cur - np.mean(t_prev)))
    df = pd.DataFrame(rows, columns=["d", "snow", "warm"]).set_index("d").dropna()
    s = H.zscore_is(df["snow"], split) - H.zscore_is(df["warm"], split)
    return H.eval_signal("8 Snowy + cold early season in Colorado -> Vail Resorts vs SPY", s, H.px("MTN"), H.px("SPY"), split, (20, 60), step_days=21, sign=1)


# ---------------------------------------------------------------- 9. hail + tornadoes + hurricanes -> insurers
def hail() -> list[dict]:
    split = "2009-01-01"
    d = pd.read_csv(C / "spc_daily.csv", index_col=0, parse_dates=True)
    m = d.resample("ME").sum()
    key = pd.Series(m.index.month, index=m.index)
    ah = H.anomaly_same_period(m["hail"], key, log=True)
    at = H.anomaly_same_period(m["torn"], key, log=True)
    h = pd.read_csv(C / "hurdat_1970.csv", dtype={"date": str})
    L = h[(h["rec"] == "L") & (h["wind"] >= 64) & (h["lat"] >= 24.4) & (h["lon"] > -98) & (h["lon"] < -67)]
    lf = pd.to_datetime(L.groupby("sid")["date"].min()).dt.to_period("M").value_counts()
    hur = pd.Series(lf.values, index=lf.index.to_timestamp(how="end").normalize()).reindex(m.index.normalize(), fill_value=0)
    hur.index = m.index
    s = (H.zscore_is(ah.dropna(), split) + H.zscore_is(at.dropna(), split)).dropna() + hur.reindex(ah.dropna().index).fillna(0)
    s = s[s.index >= "1990-01-01"].dropna()
    s.index = s.index + pd.Timedelta(days=3)  # preliminary storm reports are public within days
    ins = H.basket(["ALL", "TRV", "PGR", "CB", "HIG"])
    return H.eval_signal("9 Hail + tornado + hurricane month -> P&C insurers vs SPY", s, ins, H.px("SPY"), split, (20, 60), step_days=21, sign=-1)


# ---------------------------------------------------------------- 10. pollution + heat -> S&P
def pollution() -> list[dict]:
    split = "2013-01-01"
    pm = pd.read_csv(C / "pm25_nyc.csv", index_col=0, parse_dates=True)["pm25"]
    t = station_mean(ghcn("nyc"), "TMAX")
    zpm = core.cloud_anomaly(pm)  # same causal trailing-30-day standardisation as the cloud signal
    zt = core.cloud_anomaly(t)
    s = (zpm.clip(-3, 3) + zt.clip(-3, 3)).dropna()
    spy = H.px("SPY")
    rows = H.eval_signal("10 Smoggy + hot day in New York -> S&P next day", s, spy, None, split, (1, 5), step_days=1, sign=-1)
    return rows


# ---------------------------------------------------------------- 11. Taiwan quakes near chip fabs
def quakes() -> list[dict]:
    split = "2011-01-01"
    q = pd.read_csv(C / "quakes_taiwan.csv")
    q["t"] = pd.to_datetime(q["time"]).dt.tz_localize(None)
    q["shake"] = q["mag"] - 2.5 * np.log10(q["km_to_fab"].clip(lower=10))  # crude intensity at the nearest fab
    q = q[(q["mag"] >= 6.0) & (q["km_to_fab"] <= 150)].sort_values("t")
    ev, last = [], None
    for _, r in q.iterrows():  # one event per 7-day cluster; Taiwan quakes after 05:30 UTC hit after the Taipei close
        if last is None or (r["t"] - last).days > 7:
            ev.append(r["t"].normalize())
        last = r["t"]
    tsm = H.px("TSM")
    rows = H.eval_events("11 Big quake near Taiwan chip fabs -> TSMC vs chip index (short)", ev, tsm, H.px("^SOX"), split, (5, 20), sign=-1)
    strong = q[q["shake"] >= q["shake"].quantile(0.5)]["t"].dt.normalize()
    rows += H.eval_events("11b ...strongest half by shaking at the fab", strong, tsm, H.px("^SOX"), split, (5, 20), sign=-1)
    return rows


# ---------------------------------------------------------------- 12. hot summer + cheap gas -> utilities
def utilities() -> list[dict]:
    split = "2012-01-01"
    dd = pd.read_csv("data/energy_cache/cpc_dd.csv", index_col=0, parse_dates=True)["Population.Cooling"]
    cz = weekly_anom(dd)
    cz = cz[cz.index.month.isin([6, 7, 8, 9])]
    gas = pd.read_csv(C / "fred_DHHNGSP.csv", index_col=0, parse_dates=True).iloc[:, 0]
    gas = pd.to_numeric(gas, errors="coerce").dropna().resample("W-FRI").last()
    gz = np.log(gas).diff(4).reindex(cz.index)
    s = (H.zscore_is(cz.dropna(), split) - H.zscore_is(gz.dropna(), split)).dropna()
    return H.eval_signal("12 Hot week + falling gas price -> utilities (XLU) vs SPY", s, H.px("XLU"), H.px("SPY"), split, (5, 20), sign=1)


# ---------------------------------------------------------------- 13. UK weather -> pubs and clothing
def uk_weather() -> list[dict]:
    split = "2011-01-01"
    cet = pd.read_csv(C / "uk_cet.csv")
    ewp = pd.read_csv(C / "uk_ewp.csv")
    d = cet.merge(ewp, on="month")
    d["date"] = pd.to_datetime(d["month"]) + pd.offsets.MonthEnd(0)
    d = d.set_index("date")
    key = pd.Series(d.index.month, index=d.index)
    at = H.anomaly_same_period(d["cet"], key)
    ar = H.anomaly_same_period(d["ewp"], key, log=True)
    s = (H.zscore_is(at.dropna(), split) - H.zscore_is(ar.dropna(), split)).dropna()
    s = s[(s.index.month >= 4) & (s.index.month <= 9) & (s.index >= "1995-01-01")]
    s.index = s.index + pd.Timedelta(days=3)  # Met Office posts the month within a couple of days
    bench = H.px("^FTMC")
    rows = H.eval_signal("13a Warm + dry UK month -> pubs (JDW, MAB) vs FTSE 250", s, H.basket(["JDW.L", "MAB.L"]), bench, split, (20, 60), step_days=21, sign=1)
    rows += H.eval_signal("13b Warm + dry UK month -> clothing (NXT, MKS, ABF) vs FTSE 250", s, H.basket(["NXT.L", "MKS.L", "ABF.L"]), bench, split, (20, 60), step_days=21, sign=1)
    return rows


# ---------------------------------------------------------------- 14. wheat drought Russia + US Plains
def wheat() -> list[dict]:
    split = "2013-01-01"
    g = ghcn("wheat")
    ru = g[[c for c in g.columns if c.startswith("RS")]]
    us = g[[c for c in g.columns if c.startswith("US")]]
    parts = []
    for df in (ru, us):
        rain = monthly_station_anom(df, "PRCP", "sum")
        heat = monthly_station_anom(df, "TMAX", "mean")
        parts.append(-H.zscore_is(rain.dropna(), split) + H.zscore_is(heat.dropna(), split))
    s = pd.concat(parts, axis=1).mean(axis=1, skipna=True).dropna()
    s = s[s.index.month.isin([4, 5, 6, 7])]
    s.index = s.index + pd.Timedelta(days=7)
    return H.eval_signal("14 Dry + hot growing month in Russia & US Plains -> wheat futures", s, H.px("ZW=F"), None, split, (20, 60), step_days=21, sign=1)


IDEAS = [cars, faers, coffee, oj, cocoa, river, airlines, ski, hail, pollution, quakes, utilities, uk_weather, wheat]


def run_all() -> pd.DataFrame:
    rows = []
    for f in IDEAS:
        try:
            rows += f()
        except FileNotFoundError as e:
            rows.append({"idea": f.__name__, "period": "error", "n": 0, "note": str(e)})
    return pd.DataFrame(rows)


def oj_robustness(n_perm: int = 5000) -> dict:
    """Hurricane-over-citrus events vs OJ futures: compare with random dates from the same Aug-Nov windows of
    the same years (removes the seasonal pattern and each year's trend) and list the events."""
    h = pd.read_csv(C / "hurdat_1970.csv", dtype={"date": str})
    fl = h[(h["wind"] >= 64) & h["lat"].between(25, 30.5) & h["lon"].between(-83.5, -80)]
    hur = pd.DatetimeIndex(sorted(pd.to_datetime(fl.groupby("sid")["date"].min())))
    oj_ = H.px("OJ=F")
    ent = H.entry_dates(hur, oj_.index)
    r20 = core.fwd_ret(oj_, 20)
    ev = pd.DataFrame({"event": hur, "entry": ent}).dropna()
    ev["ret_20d_pct"] = r20.reindex(ev["entry"]).values * 100
    ev = ev.dropna()
    real = ev["ret_20d_pct"].mean()
    rng = np.random.default_rng(1)
    pools = {y: r20[(r20.index.year == y) & r20.index.month.isin([8, 9, 10, 11])].dropna() for y in ev["event"].dt.year}
    null = np.array([np.mean([pools[y].iloc[rng.integers(len(pools[y]))] * 100 for y in ev["event"].dt.year]) for _ in range(n_perm)])
    return {"events": ev, "mean_20d_pct": real, "placebo_mean_pct": null.mean(), "placebo_p": float((null >= real).mean()),
            "positive": int((ev["ret_20d_pct"] > 0).sum()), "n": len(ev)}
