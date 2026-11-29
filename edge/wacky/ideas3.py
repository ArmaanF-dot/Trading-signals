"""Batch 3 of wacky combined alt-data ideas (some deliberately wackier). Same rules as batch 2: signals fixed in
advance, known on their index date, strict date split, costs at 0.05% per side per leg and 2.5% round trip per leg.
Event studies also get a same-season random-date placebo (harness.placebo_same_season)."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H
from edge.wacky.ideas2 import ghcn, oni_by_month, station_mean, weekly_anom

C = core.C
PLACEBOS: list[dict] = []


def _events(name, dates, target, bench, split, horizons, sign):
    rows = H.eval_events(name, dates, target, bench, split, horizons, sign=sign)
    PLACEBOS.append(H.placebo_same_season(name, dates, target, bench, horizons[-1], sign=sign))
    return rows


def storm_prev6() -> pd.Series:
    g = pd.read_csv(C / "geomag.csv", index_col=0, parse_dates=True)["ap"]
    return (g >= 30).astype(float).shift(1).rolling(6, min_periods=1).max()


# A. moon + geomagnetic storms -> bitcoin
def bitcoin_moon() -> list[dict]:
    split = "2020-06-01"
    btc = H.px("BTC-USD")
    d = pd.date_range(btc.index[0], btc.index[-1])
    s = pd.Series(core.moon_score(d), index=d) - storm_prev6().reindex(d).fillna(0)
    s = s.shift(1).dropna()  # signal for day t uses info to t-1; entry is the close after its index date
    return H.eval_signal("A New moon + quiet sun -> Bitcoin (24/7, daily)", s, btc, None, split, (1, 5), step_days=1, sign=1)


# B. restless Earth -> gold
def quakes_gold() -> list[dict]:
    split = "2013-01-01"
    q = pd.read_csv(C / "quakes_global_daily.csv", index_col=0, parse_dates=True)
    w = q["n55"].resample("W-FRI").sum()
    big = q["n65"].resample("W-FRI").sum()
    an = np.log1p(w) - np.log1p(w.shift(1).rolling(52, min_periods=26).mean())
    s = (H.zscore_is(an.dropna(), split) + big.reindex(an.dropna().index).clip(upper=3)).dropna()
    return H.eval_signal("B Restless Earth week (global M5.5+ count + M6.5+ quakes) -> gold futures", s, H.px("GC=F"), None, split, (5, 20), sign=1)


# C. Chile quakes near copper mines -> copper
def chile_copper() -> list[dict]:
    split = "2012-01-01"
    q = pd.read_csv(C / "quakes_chile.csv")
    q = q[(q["mag"] >= 6.5) & (q["km_to_mine"] <= 250)]
    ev = pd.to_datetime(q["time"]).dt.tz_localize(None).dt.normalize()
    rows = _events("C Big Chile quake near copper mines -> copper futures (long)", ev, H.px("HG=F"), None, split, (5, 20), 1)
    rows += _events("C2 ...same, copper miners (FCX, SCCO) vs SPY", ev, H.basket(["FCX", "SCCO"]), H.px("SPY"), split, (5, 20), 1)
    return rows


# D. Gulf hurricanes near refineries -> refiners vs energy sector
def gulf_refiners() -> list[dict]:
    split = "2010-01-01"
    h = pd.read_csv(C / "hurdat_1970.csv", dtype={"date": str})
    g = h[(h["wind"] >= 64) & h["lat"].between(27, 31) & h["lon"].between(-97.5, -88)]
    ev = pd.to_datetime(g.groupby("sid")["date"].min())
    ref = H.basket(["VLO", "MPC", "PSX"])
    return _events("D Hurricane over Gulf refinery coast -> refiners (VLO, MPC, PSX) vs XLE", ev, ref, H.px("XLE"), split, (5, 20), 1)


# E. California smoke + heat -> California utilities
def cal_smoke() -> list[dict]:
    split = "2013-01-01"
    pm = pd.read_csv(C / "pm25_california.csv", index_col=0, parse_dates=True)["pm25"]
    t = station_mean(ghcn("california"), "TMAX")
    z = (core.cloud_anomaly(pm).clip(-3, 3) + core.cloud_anomaly(t).clip(-3, 3))
    w = z.resample("W-FRI").mean()
    w = w[w.index.month.isin([6, 7, 8, 9, 10, 11])].dropna()
    return H.eval_signal("E Smoky + hot California week -> PG&E, Edison vs XLU", w, H.basket(["PCG", "EIX"]), H.px("XLU"), split, (5, 20), sign=-1)


# F. Texas heat -> power generators
def texas_heat() -> list[dict]:
    split = "2015-01-01"
    g = ghcn("texas")
    tmean = (station_mean(g, "TMAX") + station_mean(g, "TMIN")) / 2
    cdd = (tmean - 18.3).clip(lower=0)
    an = weekly_anom(cdd)
    an = an[an.index.month.isin([6, 7, 8, 9])].dropna()
    return H.eval_signal("F Texas heat wave week -> Vistra/NRG vs XLU", an, H.basket(["VST", "NRG"]), H.px("XLU"), split, (5, 20), sign=1)


def weekend_misery() -> pd.Series:
    """Rain + cold at 8 big US metros over Sat-Sun vs the trailing 8 weekends of the same station, averaged."""
    g = ghcn("metros")
    parts = []
    for stn in sorted({c.split("_")[0] for c in g.columns}):
        p = g.get(f"{stn}_PRCP")
        t = g.get(f"{stn}_TMAX")
        if p is None or t is None:
            continue
        we = pd.DataFrame({"p": p, "t": t})
        we = we[we.index.dayofweek >= 5]
        wk = we.resample("W-SUN").agg({"p": "sum", "t": "mean"})
        zp = np.log1p(wk["p"]) - np.log1p(wk["p"]).shift(1).rolling(8, min_periods=4).mean()
        zt = -(wk["t"] - wk["t"].shift(1).rolling(8, min_periods=4).mean())
        parts.append(zp / np.log1p(wk["p"]).shift(1).rolling(52, min_periods=20).std() + zt / wk["t"].shift(1).rolling(52, min_periods=20).std())
    return pd.concat(parts, axis=1).mean(axis=1).dropna()


# G. miserable weekend -> cinemas
def cinemas() -> list[dict]:
    split = "2015-01-01"
    return H.eval_signal("G Rainy, cold weekend in big US cities -> cinemas (CNK, AMC, IMAX) vs SPY", weekend_misery(),
                         H.basket(["CNK", "AMC", "IMAX"]), H.px("SPY"), split, (1, 5), step_days=5, sign=1)


# L. miserable weekend -> pizza delivery
def pizza() -> list[dict]:
    split = "2015-01-01"
    return H.eval_signal("L Rainy, cold weekend -> pizza delivery (DPZ, PZZA) vs SPY", weekend_misery(),
                         H.basket(["DPZ", "PZZA"]), H.px("SPY"), split, (1, 5), step_days=5, sign=1)


# H. Panama Canal low water -> container shipping
def panama() -> list[dict]:
    split = "2015-01-01"
    d = pd.read_csv(C / "gatun_lake.csv", parse_dates=["date"]).set_index("date")["gatun_ft"]
    w = d.resample("W-FRI").mean()
    key = pd.Series(w.index.isocalendar().week.values, index=w.index)
    an = -H.anomaly_same_period(w, key)  # low lake = high signal
    an = an[an.index >= "2000-01-01"].dropna()
    ship = H.basket(["MAERSK-B.CO", "HLAG.DE", "MATX"])
    return H.eval_signal("H Low Panama Canal (Gatun Lake) -> container lines (Maersk, Hapag, Matson) vs SPY", an, ship, H.px("SPY"), split, (20, 60), step_days=5, sign=1)


# I. El Nino + warm Norwegian coast -> salmon farmers
def salmon() -> list[dict]:
    split = "2013-01-01"
    from edge.wacky.ideas2 import monthly_station_anom
    warm = monthly_station_anom(ghcn("norway_coast"), "TMAX", "mean")
    oni = oni_by_month()
    s = (H.zscore_is(warm.dropna(), split) + H.zscore_is(oni.reindex(warm.dropna().index).ffill().dropna(), split)).dropna()
    s.index = s.index + pd.Timedelta(days=7)
    return H.eval_signal("I El Nino + warm Norwegian coast -> salmon farmers (MOWI, SALM, LSG) vs SPY", s,
                         H.basket(["MOWI.OL", "SALM.OL", "LSG.OL"]), H.px("SPY"), split, (20, 60), step_days=21, sign=-1)


# J. hash-rate drop + Texas heat -> bitcoin miners vs bitcoin
def miners() -> list[dict]:
    split = "2022-01-01"
    h = pd.read_csv(C / "btc_hashrate.csv", parse_dates=["date"]).set_index("date")["hashrate"]
    h = h[h > 0].resample("W-FRI").mean()
    drop = -(np.log(h) - np.log(h.shift(4)))
    g = ghcn("texas")
    tmean = (station_mean(g, "TMAX") + station_mean(g, "TMIN")) / 2
    heat = weekly_anom((tmean - 18.3).clip(lower=0))
    s = (H.zscore_is(drop.loc["2017":].dropna(), split) + H.zscore_is(heat.reindex(drop.index).fillna(0).loc["2017":], split)).dropna()
    return H.eval_signal("J Hash-rate drop + Texas heat -> miners (MARA, RIOT) vs Bitcoin", s, H.basket(["MARA", "RIOT"]), H.px("BTC-USD"), split, (5, 20), sign=-1)


# K. sleep-deprived Mondays: US clock change, full moon
def dst() -> list[dict]:
    split = "2000-01-01"
    gspc = core.px("^GSPC")
    ev, ev_moon = [], []
    def nth_sunday(y, m, n):
        d = pd.Timestamp(y, m, 1)
        first = d + pd.Timedelta(days=(6 - d.dayofweek) % 7)
        return first + pd.Timedelta(weeks=n - 1)

    def last_sunday(y, m):
        d = pd.Timestamp(y, m, 1) + pd.offsets.MonthEnd(0)
        return d - pd.Timedelta(days=(d.dayofweek + 1) % 7)

    for y in range(1971, 2027):
        if y >= 2007:
            spring, fall = nth_sunday(y, 3, 2), nth_sunday(y, 11, 1)
        elif y >= 1987:
            spring, fall = nth_sunday(y, 4, 1), last_sunday(y, 10)
        else:
            spring, fall = last_sunday(y, 4), last_sunday(y, 10)
        if y in (1974, 1975):  # emergency year-round DST: skip the irregular dates
            continue
        for sun in (spring, fall):
            fri = sun - pd.Timedelta(days=2)  # position at Friday's close, known in advance
            ev.append(fri)
            if abs(core.moon_score([sun])[0]) == 1:
                ev_moon.append(fri)
    rows = _events("K Monday after US clock change -> S&P (short over the weekend)", ev, gspc, None, split, (1,), -1)
    rows += _events("K2 ...clock change near a full or new moon", ev_moon, gspc, None, split, (1,), -1)
    return rows


IDEAS = [bitcoin_moon, quakes_gold, chile_copper, gulf_refiners, cal_smoke, texas_heat, cinemas, pizza, panama, salmon, miners, dst]


def run_all() -> tuple[pd.DataFrame, pd.DataFrame]:
    PLACEBOS.clear()
    rows = []
    for f in IDEAS:
        rows += f()
    return pd.DataFrame(rows), pd.DataFrame(PLACEBOS)
