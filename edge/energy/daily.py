"""Forward log of the GFS forecast-revision signal (R) for US natural gas.

Each day: snapshot the freshest GFS forecast for the next 8 days (14 cities, gas weights), store the
national HDD/CDD per target day, and compute the day-over-day revision against yesterday's snapshot:
    R_t = sum_{k=1..6} [ F_t(t+k) - F_{t-1}(t+k) ]
exactly the quantity tested in reports/energy_alt_study.md. Alongside it we log the UNG close, so the
forward record can be scored after a couple of heating seasons. Info only: nothing here trades or alerts.
"""
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from edge.energy import forecasts as fc

SNAP = Path("data/energy/gfs_snapshots.csv")
OUT = Path("data/energy/revision_log.csv")
URL = "https://api.open-meteo.com/v1/forecast"
N = 8


def fetch_city(lat: float, lon: float) -> pd.Series | None:
    """Daily mean temperature (C) forecast for the next days, from the latest GFS run."""
    for attempt in range(4):
        try:
            r = requests.get(URL, params=dict(latitude=lat, longitude=lon, hourly="temperature_2m", models="gfs_seamless",
                                              forecast_days=N + 2, timezone="auto"), timeout=60)
        except requests.RequestException:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 200:
            h = r.json()["hourly"]
            return fc.daily_means(h["time"], h["temperature_2m"])
        time.sleep(15 * (attempt + 1))
    return None


def snapshot(issue_date: pd.Timestamp, fetch=fetch_city) -> dict | None:
    """One row: national HDD h1..h8 and CDD c1..c8 for issue_date+1 .. issue_date+8."""
    ph, pc, w = {}, {}, {}
    for name, (lat, lon, wt) in fc.CITIES.items():
        t = fetch(lat, lon)
        if t is None:
            return None
        hd, cd = fc.hdd_cdd(t)
        ph[name], pc[name], w[name] = hd, cd, wt
    hdd, cdd = fc.weighted_sum(ph, w), fc.weighted_sum(pc, w)
    row = {"issue_date": issue_date.strftime("%Y-%m-%d")}
    for k in range(1, N + 1):
        day = issue_date + pd.Timedelta(days=k)
        row[f"h{k}"], row[f"c{k}"] = hdd.get(day, np.nan), cdd.get(day, np.nan)
    return row


def revision_from_snapshots(snaps: pd.DataFrame) -> pd.DataFrame:
    """R per issue date vs the previous calendar day's snapshot (NaN if that day is missing)."""
    s = snaps.copy()
    s["issue_date"] = pd.to_datetime(s["issue_date"])
    s = s.set_index("issue_date").sort_index()
    prev = s.shift(1, freq="D").reindex(s.index)       # row issued the day before
    out = pd.DataFrame(index=s.index)
    for kind, col in (("hdd", "h"), ("cdd", "c")):
        # today's forecast for t+k is column k; yesterday's forecast for the same day is column k+1
        out[f"rev_{kind}"] = sum(s[f"{col}{k}"] - prev[f"{col}{k + 1}"] for k in range(1, 7))
    m = out.index.month
    out["rev_gated"] = np.where(np.isin(m, (11, 12, 1, 2, 3)), out["rev_hdd"],
                                np.where(np.isin(m, (6, 7, 8)), out["rev_cdd"], 0.0))
    return out


def main() -> int:
    from edge import prices
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    SNAP.parent.mkdir(parents=True, exist_ok=True)
    snaps = pd.read_csv(SNAP) if SNAP.exists() else pd.DataFrame()
    if snaps.empty or today.strftime("%Y-%m-%d") not in set(snaps["issue_date"]):
        row = snapshot(today)
        if row is None:
            print("forecast fetch failed; nothing logged today")
            return 0
        snaps = pd.concat([snaps, pd.DataFrame([row])], ignore_index=True)
        snaps.to_csv(SNAP, index=False)
    log = revision_from_snapshots(snaps)
    ung = prices.fetch_closes("UNG")
    log["ung_close"] = ung.reindex(log.index, method="ffill") if not ung.empty else np.nan
    log.round(4).to_csv(OUT)
    print(log.tail(3).to_string())
    return 0
