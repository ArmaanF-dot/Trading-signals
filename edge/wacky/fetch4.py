"""Data for batch 4 (raw -> data/wacky_raw, processed -> data/wacky_cache). Free public data only."""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from edge.wacky import fetch2
from edge.wacky.fetch import OUT, RAW, get

GROUPS4 = {"india": ["IN011170400", "IN011180800", "IN012141800", "IN011351500", "IN012041000", "IN012230300",
                     "IN005010600", "IN005150100", "IN006031000", "IN011150300", "IN004102500", "IN004051800",
                     "IN001080500", "IN012190100"]}
UK_WIND = {"heathrow": "03772099999", "glasgow": "03140099999", "aberdeen": "03091099999", "valley": "03302099999"}
TICKERS4 = ["UKW.L", "TRIG.L", "UU.L", "SVT.L", "PNN.L", "CNA.L", "GNRC", "LII", "WSO", "IDA", "AVA", "POR",
            "INDA", "^BSESN", "CCL", "RCL", "NCLH", "^IXIC"]


def uk_wind(first: int = 2000) -> None:
    url = ("https://www.ncei.noaa.gov/access/services/data/v1?dataset=global-hourly&stations={st}"
           "&startDate={y}-01-01&endDate={y}-12-31&dataTypes=WND&format=csv")
    years = range(first, pd.Timestamp.today().year + 1)
    jobs = [(st, y) for st in UK_WIND.values() for y in years]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda j: get(url.format(st=j[0], y=j[1]), RAW / "isd_wind" / f"{j[0]}_{j[1]}.csv"), jobs))
    cols = {}
    for n, st in UK_WIND.items():
        parts = []
        for y in years:
            d = pd.read_csv(RAW / "isd_wind" / f"{st}_{y}.csv", usecols=["DATE", "WND"], dtype=str).dropna()
            f = d["WND"].str.split(",", expand=True)
            if d.empty or f.shape[1] < 5:
                continue
            spd = pd.to_numeric(f[3], errors="coerce") / 10  # m/s
            ok = f[4].isin(list("01459")) & (spd < 90)
            parts.append(pd.Series(spd[ok].values, index=pd.to_datetime(d["DATE"][ok]).dt.normalize()).groupby(level=0).mean())
        cols[n] = pd.concat(parts)
    pd.DataFrame(cols).sort_index().to_csv(OUT / "uk_wind_daily.csv", float_format="%.2f")


def columbia() -> None:
    m = get("https://waterservices.usgs.gov/nwis/dv/?format=rdb&sites=14105700&parameterCd=00060"
            f"&startDT=1985-01-01&endDT={pd.Timestamp.today().date()}", RAW / "misc" / "columbia.rdb")
    r = pd.read_csv(m, sep="\t", comment="#").iloc[1:]
    pd.Series(pd.to_numeric(r.iloc[:, 3], errors="coerce").values, index=pd.to_datetime(r["datetime"]),
              name="discharge_cfs").to_csv(OUT / "columbia_flow.csv")


def solar() -> None:
    """Daily sunspot number and observed F10.7 solar radio flux from the GFZ Kp file."""
    from edge.wacky.fetch import URLS
    p = get(URLS["kp"], RAW / "kp.txt")
    rows = []
    for line in p.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        f = line.split()
        rows.append((f"{f[0]}-{f[1]}-{f[2]}", float(f[24]), float(f[25])))
    pd.DataFrame(rows, columns=["date", "sn", "f107"]).set_index("date").to_csv(OUT / "solar_daily.csv")


def main() -> None:
    old_g, old_t = fetch2.GROUPS, fetch2.TICKERS2
    fetch2.GROUPS, fetch2.TICKERS2 = GROUPS4, TICKERS4
    try:
        fetch2.prices2()
        fetch2.ghcn()
    finally:
        fetch2.GROUPS, fetch2.TICKERS2 = old_g, old_t
    columbia()
    uk_wind()
    solar()
