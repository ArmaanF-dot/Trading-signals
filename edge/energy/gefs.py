"""NOAA GEFS v12 reforecast (control member, 00Z, 2000-2019) from the public AWS bucket, reduced to city temperatures.

Only the byte range of the records we need is downloaded (index file gives offsets), and only two 2 m temperature
records per target day (12Z and the following 00Z, a rough daily mean) for leads 1..7. One row per issue date.
"""
import datetime as dt
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from edge.energy.forecasts import CITIES, EU_CITIES

BUCKET = "https://noaa-gefs-retrospective.s3.amazonaws.com/GEFSv12/reforecast"
CACHE = Path("data/energy_cache/gefs")
LEADS = (1, 2, 3, 4, 5, 6, 7)
ALL = {**CITIES, **{f"EU_{k}": v for k, v in EU_CITIES.items()}}
# forecast hours (from 00Z issue) of the two samples for target day issue+k: k*24+12 and k*24+24
HOURS = [h for k in LEADS for h in (24 * k + 12, 24 * k + 24)]
SESSION = requests.Session()


def url(day: dt.date, member: str = "c00") -> str:
    d = day.strftime("%Y%m%d")
    return f"{BUCKET}/{day.year}/{d}00/{member}/Days:1-10/tmp_2m_{d}00_{member}.grib2"


def parse_index(text: str) -> dict[int, tuple[int, int | None]]:
    """forecast hour -> (start, end) byte range from a wgrib2 .idx file (end None for the last record)."""
    rows = []
    for line in text.splitlines():
        p = line.split(":")
        if len(p) > 6 and "hour fcst" in p[5]:
            rows.append((int(p[5].split()[0]), int(p[1])))
    out = {}
    for i, (h, a) in enumerate(rows):
        out[h] = (a, rows[i + 1][1] - 1 if i + 1 < len(rows) else None)
    return out


def _get(u: str, rng: str | None = None, tries: int = 5) -> bytes | None:
    for a in range(tries):
        try:
            r = SESSION.get(u, headers={"Range": rng} if rng else {}, timeout=90)
            if r.status_code in (200, 206):
                return r.content
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(2 * (a + 1))
    return None


class Grid:
    """Nearest-grid-point lookup built from the first message decoded."""
    def __init__(self, lats: np.ndarray, lons: np.ndarray, ny: int, nx: int):
        self.lats, self.lons, self.shape = lats, lons, (ny, nx)
        self.idx = None


def decode_points(buf: bytes, pts: list[tuple[float, float]], cache: dict) -> np.ndarray:
    import eccodes
    h = eccodes.codes_new_from_message(buf)
    try:
        v = eccodes.codes_get_values(h)
        key = ("idx", len(v))                       # grids differ between archive eras (e.g. ECMWF 0.4 vs 0.25 degrees)
        if key not in cache:
            la = eccodes.codes_get_array(h, "latitudes")
            lo = eccodes.codes_get_array(h, "longitudes")
            lo = np.where(lo > 180, lo - 360, lo)
            cache[key] = [int(np.argmin((la - a) ** 2 + ((lo - b) * np.cos(np.radians(a))) ** 2)) for a, b in pts]
        return v[cache[key]] - 273.15
    finally:
        eccodes.codes_release(h)


def fetch_day(day: dt.date, member: str = "c00", cache: dict | None = None) -> pd.Series | None:
    """Daily-mean temperature (C) per city and lead for the forecast issued at 00Z on `day`."""
    cache = cache if cache is not None else {}
    u = url(day, member)
    idx = _get(u + ".idx")
    if idx is None:
        return None
    rng = parse_index(idx.decode())
    names = list(ALL)
    pts = [(ALL[n][0], ALL[n][1]) for n in names]
    vals = {}
    for h in HOURS:
        if h not in rng:
            return None
        a, b = rng[h]
        buf = _get(u, f"bytes={a}-{b if b else ''}")
        if buf is None:
            return None
        vals[h] = decode_points(buf, pts, cache)
    data = {}
    for k in LEADS:
        m = (vals[24 * k + 12] + vals[24 * k + 24]) / 2
        for n, x in zip(names, m):
            data[(n, k)] = x
    return pd.Series(data)


def in_season(d: dt.date) -> bool:
    return d.month in (11, 12, 1, 2, 3, 6, 7, 8) or (d.month == 10 and d.day >= 28) or (d.month == 4 and d.day <= 2) or (d.month == 5 and d.day >= 30) or (d.month == 9 and d.day <= 1)


def fetch_year(year: int, member: str = "c00", workers: int = 24, all_days: bool = False) -> Path:
    """Cache one CSV per year: index = issue date, columns 'City|lead'. Resumable by day via the CSV itself."""
    path = CACHE / f"{member}_{year}.csv"
    have = pd.read_csv(path, index_col=0, parse_dates=True) if path.exists() else pd.DataFrame()
    days = [dt.date(year, 1, 1) + dt.timedelta(days=i) for i in range(366 if year % 4 == 0 else 365)]
    days = [d for d in days if (all_days or in_season(d)) and pd.Timestamp(d) not in have.index]
    if not days:
        return path
    caches: dict = {}

    def work(d):
        import threading
        c = caches.setdefault(threading.get_ident(), {})
        return d, fetch_day(d, member, c)

    rows = {}
    with ThreadPoolExecutor(workers) as ex:
        for d, s in ex.map(work, days):
            if s is not None:
                rows[pd.Timestamp(d)] = {f"{a}|{b}": v for (a, b), v in s.items()}
    new = pd.DataFrame.from_dict(rows, orient="index")
    out = pd.concat([have, new]).sort_index()
    CACHE.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, float_format="%.2f")
    return path


if __name__ == "__main__":
    import sys
    member = sys.argv[3] if len(sys.argv) > 3 else "c00"
    for y in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
        t = time.time()
        p = fetch_year(y, member)
        print(y, p, f"{time.time() - t:.0f}s", flush=True)
