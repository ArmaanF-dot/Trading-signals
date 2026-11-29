"""Archived GFS forecasts (Open-Meteo "previous runs" API) turned into gas-weighted heating/cooling degree days.

`temperature_2m_previous_dayN` is the forecast for an hour made roughly N days before that hour, so a
daily mean at lead N is only knowable at the *end* of the day N days before the target. Callers must
therefore trade no earlier than the next close after the issue day.

City weights approximate the share of US residential gas heating demand; they are rounded guesses
and are repeated in the report as a limitation.
"""
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

API = "https://previous-runs-api.open-meteo.com/v1/forecast"
CACHE = Path("data/energy_cache/fc")
LEADS = (1, 2, 3, 4, 5, 6, 7)

# name: (lat, lon, weight)
CITIES = {
    "Chicago": (41.88, -87.63, 1.6), "New York": (40.71, -74.01, 1.8), "Philadelphia": (39.95, -75.17, 0.9),
    "Boston": (42.36, -71.06, 0.8), "Detroit": (42.33, -83.05, 1.0), "Minneapolis": (44.98, -93.27, 0.8),
    "Pittsburgh": (40.44, -80.0, 0.7), "Los Angeles": (34.05, -118.24, 1.0), "Dallas": (32.78, -96.8, 0.8),
    "Atlanta": (33.75, -84.39, 0.7), "Denver": (39.74, -104.99, 0.6), "Seattle": (47.61, -122.33, 0.5),
    "Columbus": (39.96, -83.0, 0.6), "Houston": (29.76, -95.37, 0.6),
}


def hdd_cdd(temp_c: pd.Series, base_f: float = 65.0) -> tuple[pd.Series, pd.Series]:
    """Daily mean temperature (C) to HDD/CDD (F base 65)."""
    f = temp_c * 9 / 5 + 32
    return (base_f - f).clip(lower=0), (f - base_f).clip(lower=0)


def daily_means(times, values) -> pd.Series:
    """Hourly list to local-date daily mean; days with fewer than 20 valid hours are NaN."""
    s = pd.Series(values, index=pd.to_datetime(times), dtype=float)
    g = s.groupby(s.index.normalize())
    out = g.mean()
    out[g.count() < 20] = np.nan
    return out


def fetch_city_year(name: str, year: int, model: str = "gfs_seamless", tries: int = 6, cities: dict | None = None) -> pd.DataFrame | None:
    """Daily mean temperature forecasts at leads 1..7 for one city-year, cached on disk."""
    path = CACHE / f"{name.replace(' ', '_')}_{model}_{year}.csv"
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=True)
    lat, lon, _ = (cities or CITIES)[name]
    start = f"{year}-01-01"
    end = min(pd.Timestamp(f"{year}-12-31"), pd.Timestamp.today().normalize() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    params = dict(latitude=lat, longitude=lon, start_date=start, end_date=end, models=model, timezone="auto",
                  hourly=",".join(f"temperature_2m_previous_day{n}" for n in LEADS))
    for attempt in range(tries):
        try:
            r = requests.get(API, params=params, timeout=120)
        except requests.RequestException:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 200:
            h = r.json()["hourly"]
            df = pd.DataFrame({f"lead{n}": daily_means(h["time"], h[f"temperature_2m_previous_day{n}"]) for n in LEADS})
            path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(path)
            return df
        time.sleep(20 * (attempt + 1))   # 429: shared-IP daily limits come and go
    return None


EU_CITIES = {
    "London": (51.51, -0.13, 2.0), "Manchester": (53.48, -2.24, 0.7), "Berlin": (52.52, 13.41, 1.5),
    "Frankfurt": (50.11, 8.68, 1.0), "Paris": (48.86, 2.35, 1.5), "Amsterdam": (52.37, 4.9, 1.0),
    "Milan": (45.46, 9.19, 1.5), "Rome": (41.9, 12.5, 0.7),
}


def national_dd(years, model: str = "gfs_seamless", cities: dict | None = None,
                base_f: float = 65.0) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Weighted (HDD, CDD) per lead (columns lead1..lead7, index = target date). Needs every city-year."""
    ph, pc, w = {}, {}, {}
    for name, (_, _, wt) in (cities or CITIES).items():
        frames = [fetch_city_year(name, y, model, cities=cities) for y in years]
        if any(f is None for f in frames):
            return None
        t = pd.concat(frames)
        ph[name], pc[name] = hdd_cdd(t, base_f)
        w[name] = wt
    return weighted_sum(ph, w), weighted_sum(pc, w)


def weighted_sum(parts: dict, w: dict) -> pd.DataFrame:
    tot = sum(w.values())
    out = sum(parts[k].mul(w[k]) for k in parts) / tot
    return out


if __name__ == "__main__":
    import sys
    yrs = range(int(sys.argv[1]), int(sys.argv[2]) + 1)
    for name in CITIES:
        for y in yrs:
            ok = fetch_city_year(name, y) is not None
            print(name, y, "ok" if ok else "FAILED", flush=True)
