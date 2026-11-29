"""Downloads raw free data into data/wacky_raw (git-ignored) and writes small processed CSVs to data/wacky_cache.

Sources (all free, no keys, no personal data):
  NOAA ISD global-hourly (GF1 total cloud cover): New York LaGuardia 72503014732, London Heathrow 03772099999
  GFZ Potsdam Kp/Ap geomagnetic index since 1932
  CMU Delphi Epidata FluView (CDC ILINet weighted ILI, national, 1997 on)
  NOAA CPC population-weighted heating degree days (reused from data/energy_cache)
  NOAA NHC HURDAT2 Atlantic best tracks; NOAA CPC Oceanic Nino Index
  Yahoo chart endpoint for prices
"""
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

RAW = Path("data/wacky_raw")
OUT = Path("data/wacky_cache")
UA = {"User-Agent": "Mozilla/5.0"}
STATIONS = {"nyc": "72503014732", "lon": "03772099999"}
# local morning hours (UTC) used for "morning cloud": New York 06-10 local ~ 11-14 UTC, London 06-09 UTC
MORNING_UTC = {"nyc": (11, 14), "lon": (6, 9)}
TICKERS = ["^GSPC", "^FTSE", "SPY", "HD", "LOW", "ALL", "TRV", "PGR", "CB", "HIG",
           "KMB", "CVS", "QDEL", "CLX", "PG", "GILD", "CHD"]
URLS = {
    "kp": "https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt",
    "flu": "https://api.delphi.cmu.edu/epidata/fluview/?regions=nat&epiweeks=199701-203052",
    "hurdat": "https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2024-040425.txt",
    "oni": "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt",
    "isd": ("https://www.ncei.noaa.gov/access/services/data/v1?dataset=global-hourly&stations={st}"
            "&startDate={y}-01-01&endDate={y}-12-31&dataTypes=GF1&format=csv"),
    "yahoo": "https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=0&period2=2000000000&interval=1d",
}


def get(url: str, path: Path, tries: int = 4) -> Path:
    if path.exists() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    for i in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=300)
            if r.status_code == 200 and r.content:
                path.write_bytes(r.content)
                return path
        except requests.RequestException:
            pass
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"download failed: {url}")


def parse_gf1(path: Path, hours: tuple[int, int]) -> pd.Series:
    """Daily mean total cloud cover (oktas 0-8) over the morning UTC hours; codes 9/99 dropped."""
    d = pd.read_csv(path, usecols=["DATE", "GF1"], dtype=str).dropna()
    t = pd.to_datetime(d["DATE"])
    okta = pd.to_numeric(d["GF1"].str.split(",").str[0], errors="coerce")
    m = (t.dt.hour >= hours[0]) & (t.dt.hour <= hours[1]) & (okta <= 8)
    s = pd.Series(okta[m].values, index=t[m].dt.normalize())
    return s.groupby(level=0).mean()


def cloud(first_year: int = 1973, last_year: int | None = None) -> None:
    last_year = last_year or pd.Timestamp.today().year
    jobs = [(c, st, y) for c, st in STATIONS.items() for y in range(first_year, last_year + 1)]
    def one(j):
        c, st, y = j
        return get(URLS["isd"].format(st=st, y=y), RAW / "isd" / f"{st}_{y}.csv")
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, jobs))
    cols = {}
    for c, st in STATIONS.items():
        parts = [parse_gf1(RAW / "isd" / f"{st}_{y}.csv", MORNING_UTC[c]) for y in range(first_year, last_year + 1)]
        cols[c] = pd.concat(parts)
    pd.DataFrame(cols).round(3).to_csv(OUT / "cloud_morning.csv")


def kp() -> None:
    p = get(URLS["kp"], RAW / "kp.txt")
    rows = []
    for line in p.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        f = line.split()
        rows.append((f"{f[0]}-{f[1]}-{f[2]}", float(f[23]), max(float(x) for x in f[7:15])))
    d = pd.DataFrame(rows, columns=["date", "ap", "kp_max"]).set_index("date")
    d = d[d["ap"] >= 0]
    d.to_csv(OUT / "geomag.csv")


def flu() -> None:
    p = get(URLS["flu"], RAW / "flu_nat.json")
    e = pd.DataFrame(json.loads(p.read_text())["epidata"])[["epiweek", "wili", "num_patients"]]
    # first-published values (lag 1 = as released the week after), available from late 2003
    p1 = get(URLS["flu"] + "&lag=1", RAW / "flu_nat_lag1.json")
    e1 = pd.DataFrame(json.loads(p1.read_text())["epidata"])[["epiweek", "wili"]].rename(columns={"wili": "wili_first"})
    e = e.merge(e1, on="epiweek", how="left")
    e.sort_values("epiweek").to_csv(OUT / "flu_nat.csv", index=False)


def hurricanes() -> None:
    p = get(URLS["hurdat"], RAW / "hurdat2.txt")
    rows, sid, name = [], None, None
    for line in p.read_text().splitlines():
        f = [x.strip() for x in line.split(",")]
        if f[0][:2] == "AL" and len(f[0]) == 8:
            sid, name = f[0], f[1]
            continue
        lat = float(f[4][:-1]) * (1 if f[4][-1] == "N" else -1)
        lon = float(f[5][:-1]) * (-1 if f[5][-1] == "W" else 1)
        rows.append((sid, name, f[0], f[1], f[2], f[3], lat, lon, int(f[6])))
    d = pd.DataFrame(rows, columns=["sid", "name", "date", "time", "rec", "status", "lat", "lon", "wind"])
    d = d[d["date"].str[:4].astype(int) >= 1970]
    d.to_csv(OUT / "hurdat_1970.csv", index=False)
    o = get(URLS["oni"], RAW / "oni.txt")
    oni = pd.read_csv(o, sep=r"\s+")
    oni.columns = ["seas", "year", "total", "anom"]
    oni.to_csv(OUT / "oni.csv", index=False)


def prices() -> None:
    for s in TICKERS:
        p = get(URLS["yahoo"].format(s=urllib.parse.quote(s)), RAW / "px" / f"{s}.json")
        r = json.loads(p.read_text())["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
        idx = pd.to_datetime(r["timestamp"], unit="s").normalize()
        df = pd.DataFrame({"open": q["open"], "close": q["close"], "adj": adj}, index=idx).dropna(subset=["adj"])
        df = df[~df.index.duplicated(keep="last")]
        df.round(6).to_csv(OUT / f"px_{s.replace('^', '_')}.csv")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for step in (kp, flu, hurricanes, prices, cloud):
        print("fetch", step.__name__, flush=True)
        step()
