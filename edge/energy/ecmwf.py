"""ECMWF IFS open-data forecasts (AWS, from 2023-01-18) reduced to city temperatures, same layout as gefs.py.

Layout changed twice: 0p4-beta (Jan 2023 - Feb 2024), then ifs/0p25 from 1 Mar 2024. Only the '2t' record of the
forecast hours we need is downloaded (the .index file is JSON lines with byte offsets). 00Z run, leads 1..7,
two samples a day (12Z and the following 00Z), the same recipe as the GEFS reforecast.
"""
import datetime as dt
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from edge.energy import gefs

BUCKET = "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com"
CACHE = Path("data/energy_cache/ecmwf")
START = dt.date(2023, 1, 18)


def base(day: dt.date) -> str:
    d = day.strftime("%Y%m%d")
    sub = "ifs/0p25/oper" if day >= dt.date(2024, 3, 1) else "0p4-beta/oper"
    return f"{BUCKET}/{d}/00z/{sub}/{d}000000"


def two_t_range(index_text: str) -> tuple[int, int] | None:
    for line in index_text.splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if j.get("param") == "2t":
            return j["_offset"], j["_offset"] + j["_length"] - 1
    return None


def fetch_day(day: dt.date, cache: dict) -> pd.Series | None:
    names = list(gefs.ALL)
    pts = [(gefs.ALL[n][0], gefs.ALL[n][1]) for n in names]
    vals = {}
    for h in gefs.HOURS:
        u = f"{base(day)}-{h}h-oper-fc"
        idx = gefs._get(u + ".index")
        if idx is None:
            return None
        rng = two_t_range(idx.decode())
        if rng is None:
            return None
        buf = gefs._get(u + ".grib2", f"bytes={rng[0]}-{rng[1]}")
        if buf is None:
            return None
        vals[h] = gefs.decode_points(buf, pts, cache)
    data = {}
    for k in gefs.LEADS:
        m = (vals[24 * k + 12] + vals[24 * k + 24]) / 2
        for n, x in zip(names, m):
            data[(n, k)] = x
    return pd.Series(data)


def fetch_range(start: dt.date, end: dt.date, workers: int = 16) -> Path:
    path = CACHE / "ecmwf_00z.csv"
    have = pd.read_csv(path, index_col=0, parse_dates=True) if path.exists() else pd.DataFrame()
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    days = [d for d in days if gefs.in_season(d) and pd.Timestamp(d) not in have.index]
    caches: dict = {}

    def work(d):
        return d, fetch_day(d, caches.setdefault(threading.get_ident(), {}))

    rows = {}
    with ThreadPoolExecutor(workers) as ex:
        for d, s in ex.map(work, days):
            if s is not None:
                rows[pd.Timestamp(d)] = {f"{a}|{b}": v for (a, b), v in s.items()}
    out = pd.concat([have, pd.DataFrame.from_dict(rows, orient="index")]).sort_index()
    CACHE.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, float_format="%.2f")
    return path


if __name__ == "__main__":
    import sys
    t = time.time()
    a = dt.date.fromisoformat(sys.argv[1])
    b = dt.date.fromisoformat(sys.argv[2])
    print(fetch_range(a, b), f"{time.time() - t:.0f}s", flush=True)
