"""Data for batch 3 of the wacky combos (raw -> data/wacky_raw, processed -> data/wacky_cache). Free public data only."""
import json
import zipfile

import pandas as pd

from edge.wacky import fetch2
from edge.wacky.fetch import OUT, RAW, get

GROUPS3 = {
    "texas": ["USW00003927", "USW00012960"],
    "california": ["USW00023174", "USW00023234", "USW00023232"],
    "norway_coast": ["NO000014030", "NOE00110725", "NOE00133650"],
    # big US metro airports for weekend weather (NY, Chicago, LA, Houston, Phoenix, Philadelphia, Dallas, Atlanta)
    "metros": ["USW00094789", "USW00094846", "USW00023174", "USW00012960", "USW00023183", "USW00013739",
               "USW00003927", "USW00013874"],
}
TICKERS3 = ["BTC-USD", "GC=F", "HG=F", "VLO", "MPC", "PSX", "XLE", "PCG", "EIX", "VST", "NRG", "CNK", "AMC", "IMAX",
            "MAERSK-B.CO", "HLAG.DE", "MATX", "^OMXC25", "^GDAXI", "MOWI.OL", "SALM.OL", "LSG.OL", "OSEBX.OL", "MARA",
            "RIOT", "DPZ", "PZZA", "FCX", "SCCO", "COPX"]
CHILE_MINES = {"Escondida": (-24.27, -69.07), "Chuquicamata": (-22.30, -68.90), "Collahuasi": (-20.97, -68.70),
               "Los Pelambres": (-31.70, -70.50), "El Teniente": (-34.08, -70.35), "Los Bronces": (-33.15, -70.28)}


def ghcn3() -> None:
    old_groups = fetch2.GROUPS
    fetch2.GROUPS = GROUPS3
    try:
        fetch2.ghcn()
    finally:
        fetch2.GROUPS = old_groups


def quakes() -> None:
    today = pd.Timestamp.today().date()
    frames = []
    for a, b in (("1990-01-01", "2000-01-01"), ("2000-01-01", "2010-01-01"), ("2010-01-01", "2018-01-01"), ("2018-01-01", str(today))):
        p = get(f"https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime={a}&endtime={b}&minmagnitude=5.5",
                RAW / "misc" / f"quakes_global_{a[:4]}.csv")
        frames.append(pd.read_csv(p, usecols=["time", "latitude", "longitude", "mag"]))
    g = pd.concat(frames).drop_duplicates()
    g["date"] = pd.to_datetime(g["time"]).dt.tz_localize(None).dt.normalize()
    daily = g.groupby("date").agg(n55=("mag", "size"), n65=("mag", lambda m: int((m >= 6.5).sum())), maxmag=("mag", "max"))
    daily.to_csv(OUT / "quakes_global_daily.csv")
    ch = g[g["latitude"].between(-36, -18) & g["longitude"].between(-74, -66) & (g["mag"] >= 6.0)].copy()
    ch["km_to_mine"] = [min(fetch2.hav((r.latitude, r.longitude), m) for m in CHILE_MINES.values()) for r in ch.itertuples()]
    ch[["time", "latitude", "longitude", "mag", "km_to_mine"]].to_csv(OUT / "quakes_chile.csv", index=False)


def canal_hash() -> None:
    p = get("https://evtms-rpts.pancanal.com/eng/h2o/Download_Gatun_Lake_Water_Level_History.csv", RAW / "misc" / "gatun.csv")
    d = pd.read_csv(p)
    d.columns = ["date", "gatun_ft"]
    d["gatun_ft"] = pd.to_numeric(d["gatun_ft"], errors="coerce")
    d.dropna().to_csv(OUT / "gatun_lake.csv", index=False)
    h = get("https://api.blockchain.info/charts/hash-rate?timespan=all&format=json&sampled=false", RAW / "misc" / "hashrate.json")
    v = json.loads(h.read_text())["values"]
    pd.DataFrame({"date": pd.to_datetime([x["x"] for x in v], unit="s").date, "hashrate": [x["y"] for x in v]}).to_csv(
        OUT / "btc_hashrate.csv", index=False)


def pm25_ca() -> None:
    frames = []
    for y in range(1999, pd.Timestamp.today().year + 1):
        p = RAW / "epa" / f"pm25_{y}.zip"
        get(f"https://aqs.epa.gov/aqsweb/airdata/daily_88101_{y}.zip", p)
        with zipfile.ZipFile(p) as z:
            d = pd.read_csv(z.open(z.namelist()[0]), usecols=["State Code", "Date Local", "Arithmetic Mean"], dtype={"State Code": str})
        d = d[d["State Code"].str.lstrip("0") == "6"]
        frames.append(d.groupby("Date Local")["Arithmetic Mean"].median())
    s = pd.concat(frames)
    s.index = pd.to_datetime(s.index)
    s.sort_index().rename("pm25").to_csv(OUT / "pm25_california.csv", float_format="%.2f")


def prices3() -> None:
    old = fetch2.TICKERS2
    fetch2.TICKERS2 = TICKERS3
    try:
        fetch2.prices2()
    finally:
        fetch2.TICKERS2 = old


def main() -> None:
    for step in (prices3, quakes, canal_hash, ghcn3, pm25_ca):
        print("fetch3", step.__name__, flush=True)
        step()
