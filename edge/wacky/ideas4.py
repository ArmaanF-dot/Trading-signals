"""Batch 4 of wacky combined alt-data ideas. Same rules as batches 2-3 (see harness.py)."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H
from edge.wacky.ideas2 import ghcn, monthly_station_anom, station_mean, weekly_anom
from edge.wacky.ideas3 import PLACEBOS, _events

C = core.C


def uk_monthly() -> pd.DataFrame:
    cet = pd.read_csv(C / "uk_cet.csv")
    ewp = pd.read_csv(C / "uk_ewp.csv")
    d = cet.merge(ewp, on="month")
    d["date"] = pd.to_datetime(d["month"]) + pd.offsets.MonthEnd(0)
    d = d.set_index("date")
    key = pd.Series(d.index.month, index=d.index)
    d["t_an"] = H.anomaly_same_period(d["cet"], key)
    d["r_an"] = H.anomaly_same_period(d["ewp"], key, log=True)
    return d


# 1. windy UK month -> listed wind funds
def uk_wind() -> list[dict]:
    split = "2019-01-01"
    w = pd.read_csv(C / "uk_wind_daily.csv", index_col=0, parse_dates=True)
    m = w.resample("ME").mean().mean(axis=1)
    key = pd.Series(m.index.month, index=m.index)
    an = H.anomaly_same_period(m, key).dropna()
    an.index = an.index + pd.Timedelta(days=2)  # weather station data is out within a day or two
    return H.eval_signal("1 Windy UK month (4 airports) -> wind funds (UKW, TRIG) vs FTSE 250", an,
                         H.basket(["UKW.L", "TRIG.L"]), H.px("^FTMC"), split, (20, 60), step_days=21, sign=1)


# 2. dry UK month -> water utilities (hosepipe bans, fines, Ofwat headlines)
def uk_water() -> list[dict]:
    split = "2008-01-01"
    d = uk_monthly()
    s = (-d["r_an"] + d["t_an"] / d["t_an"].std()).dropna()  # dry + hot
    s = s[s.index >= "1991-01-01"]
    s.index = s.index + pd.Timedelta(days=3)
    return H.eval_signal("2 Dry, hot UK month -> water companies (UU, SVT, PNN) vs FTSE 250", s,
                         H.basket(["UU.L", "SVT.L", "PNN.L"]), H.px("^FTMC"), split, (20, 60), step_days=21, sign=-1)


# 3. cold UK winter month -> Centrica
def uk_cold() -> list[dict]:
    split = "2010-01-01"
    d = uk_monthly()
    s = -d["t_an"]
    s = s[s.index.month.isin([11, 12, 1, 2, 3]) & (s.index >= "1997-01-01")].dropna()
    s.index = s.index + pd.Timedelta(days=3)
    return H.eval_signal("3 Cold UK winter month -> Centrica vs FTSE 250", s, H.px("CNA.L"), H.px("^FTMC"), split, (20, 60), step_days=21, sign=1)


# 4. power-outage weather -> Generac
def generac() -> list[dict]:
    split = "2017-01-01"
    spc = pd.read_csv(C / "spc_daily.csv", index_col=0, parse_dates=True)
    w = spc.resample("W-FRI").sum()
    key = pd.Series(w.index.isocalendar().week.values, index=w.index)
    torn = H.anomaly_same_period(w["torn"], key, log=True)
    h = pd.read_csv(C / "hurdat_1970.csv", dtype={"date": str})
    L = h[(h["rec"] == "L") & (h["wind"] >= 64) & (h["lat"] >= 24.4) & (h["lon"] > -98) & (h["lon"] < -67)]
    lf = pd.to_datetime(L.groupby("sid")["date"].min())
    hur = pd.Series(1.0, index=lf.values).resample("W-FRI").sum().reindex(w.index).fillna(0)
    dd = pd.read_csv("data/energy_cache/cpc_dd.csv", index_col=0, parse_dates=True)
    heat = weekly_anom(dd["Population.Cooling"]) + weekly_anom(dd["Population.Heating"])  # temperature extremes
    s = (H.zscore_is(torn.dropna(), split) + 2 * hur + H.zscore_is(heat.reindex(w.index).dropna(), split)).dropna()
    s = s[s.index >= "2010-03-01"]
    return H.eval_signal("4 Outage weather week (tornadoes + hurricane landfall + temperature extremes) -> Generac vs SPY", s,
                         H.px("GNRC"), H.px("SPY"), split, (5, 20), sign=1)


# 5. hot US summer week -> HVAC makers/distributors
def hvac() -> list[dict]:
    split = "2012-01-01"
    dd = pd.read_csv("data/energy_cache/cpc_dd.csv", index_col=0, parse_dates=True)["Population.Cooling"]
    s = weekly_anom(dd)
    s = s[s.index.month.isin([5, 6, 7, 8, 9])].dropna()
    return H.eval_signal("5 Hot US summer week -> HVAC (Lennox, Watsco) vs SPY", s, H.basket(["LII", "WSO"]), H.px("SPY"), split, (5, 20), sign=1)


# 6. low Columbia River -> Pacific NW hydro utilities
def hydro() -> list[dict]:
    split = "2012-01-01"
    q = pd.read_csv(C / "columbia_flow.csv", index_col=0, parse_dates=True).iloc[:, 0]
    w = q.resample("W-FRI").mean()
    key = pd.Series(w.index.isocalendar().week.values, index=w.index)
    low = -H.anomaly_same_period(np.log(w), key).dropna()
    return H.eval_signal("6 Low Columbia River flow -> NW hydro utilities (IDA, AVA, POR) vs XLU", low,
                         H.basket(["IDA", "AVA", "POR"]), H.px("XLU"), split, (20, 60), step_days=5, sign=-1)


# 7. weak Indian monsoon -> Indian equities
def monsoon() -> list[dict]:
    split = "2013-01-01"
    rain = monthly_station_anom(ghcn("india"), "PRCP", "sum")
    s = rain[rain.index.month.isin([6, 7, 8, 9])].dropna()
    s.index = s.index + pd.Timedelta(days=7)
    rows = H.eval_signal("7 Wet Indian monsoon month -> Sensex vs SPY", s, H.px("^BSESN"), H.px("SPY"), split, (20, 60), step_days=21, sign=1)
    return rows


# 8. Caribbean hurricanes -> cruise lines
def cruise() -> list[dict]:
    split = "2010-01-01"
    h = pd.read_csv(C / "hurdat_1970.csv", dtype={"date": str})
    g = h[(h["wind"] >= 64) & h["lat"].between(15, 28) & h["lon"].between(-88, -60)]
    ev = pd.to_datetime(g.groupby("sid")["date"].min())
    return _events("8 Hurricane in the Caribbean cruise zone -> cruise lines (CCL, RCL, NCLH) vs SPY (short)", ev,
                   H.basket(["CCL", "RCL", "NCLH"]), H.px("SPY"), split, (5, 20), -1)


# 9. active Sun (solar radio flux) -> Nasdaq
def solar() -> list[dict]:
    split = "2000-01-01"
    rows: list[dict] = []
    g = pd.read_csv(C / "geomag.csv", index_col=0, parse_dates=True)
    sn = pd.read_csv(C / "solar_daily.csv", index_col=0, parse_dates=True)["f107"] if (C / "solar_daily.csv").exists() else None
    if sn is None:
        return rows
    f = sn.where(sn > 0).resample("W-FRI").mean()
    chg = (np.log(f) - np.log(f.shift(4))).dropna()
    s = H.zscore_is(chg, split) - H.zscore_is(g["ap"].resample("W-FRI").mean().reindex(chg.index), split)
    return H.eval_signal("9 Sun brightening in radio (F10.7 rising) on quiet geomagnetic weeks -> Nasdaq", s.dropna(),
                         H.px("^IXIC"), None, split, (5, 20), sign=1)


IDEAS = [uk_wind, uk_water, uk_cold, generac, hvac, hydro, monsoon, cruise, solar]


def run_all() -> tuple[pd.DataFrame, pd.DataFrame]:
    PLACEBOS.clear()
    rows = []
    for f in IDEAS:
        rows += f()
    return pd.DataFrame(rows), pd.DataFrame(PLACEBOS)
