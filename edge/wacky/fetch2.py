"""Data for the second batch of wacky combos. Raw files go to data/wacky_raw (git-ignored); small processed
CSVs go to data/wacky_cache. All sources are free public data; NHTSA complaint text, cities and VINs are
never kept: only weekly counts per car make.
"""
import io
import json
import subprocess
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor
from math import asin, cos, radians, sin, sqrt

import numpy as np
import pandas as pd
import requests

from edge.wacky.fetch import OUT, RAW, UA, get

GHCN = ("https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries&stations={st}"
        "&startDate=1985-01-01&endDate={end}&dataTypes=PRCP,SNOW,TMAX,TMIN&format=csv&units=metric")
GROUPS = {
    "coffee": ["BR001946002", "BR001943012", "BR00E4-1230", "BR002245032", "BR00E2-0220"],
    "florida": ["USW00012815", "USW00012842"],
    "cocoa": ["IV000005548", "IV000005555", "IV000005557", "IV000005562", "IVM00065560", "IVM00065563",
              "IVM00065594", "GHM00065442", "GHM00065439", "GHM00065445"],
    "wheat": ["RSM00034123", "RSM00034545", "RSM00034838", "RSM00034861", "RSM00034922", "RSM00034954",
              "RSM00034655", "USW00003928", "USW00013985", "USW00013967", "USW00023047"],
    "ski": ["USC00050909", "USC00052281", "USC00058575", "USC00057936"],
    "hubs": ["USW00094846", "USW00003017", "USW00094789", "USW00014734", "USW00014739", "USW00094847",
             "USW00014922", "USW00014732", "USW00013874", "USW00013743"],
    "nyc": ["USW00094728"],
}
TICKERS2 = ["KC=F", "OJ=F", "CC=F", "ZW=F", "ADM", "BG", "KEX", "UNP", "CSX", "DAL", "UAL", "AAL", "LUV", "JBLU",
            "ALK", "MTN", "TSM", "^SOX", "XLU", "GM", "F", "TM", "HMC", "STLA", "TSLA", "JDW.L", "MAB.L", "NXT.L",
            "MKS.L", "ABF.L", "^FTMC", "VRTX", "REGN", "BIIB", "JAZZ", "INCY", "UTHR", "NBIX", "ACAD", "SRPT",
            "EXEL", "ABBV", "AMGN", "BMY", "MRK", "LLY", "NVO", "ALKS", "CORT", "SUPN"]
FAB_SITES = {"Hsinchu": (24.78, 121.00), "Taichung": (24.21, 120.62), "Tainan": (23.10, 120.27)}
MAKES = {"GM": ["CHEVROLET", "GMC", "BUICK", "CADILLAC", "PONTIAC", "SATURN", "OLDSMOBILE", "HUMMER"],
         "F": ["FORD", "LINCOLN", "MERCURY"], "TM": ["TOYOTA", "LEXUS", "SCION"], "HMC": ["HONDA", "ACURA"],
         "TSLA": ["TESLA"], "STLA": ["CHRYSLER", "DODGE", "JEEP", "RAM", "FIAT"]}
# drug brand name -> ticker of the company that sells it (US-listed, drug is material to the company)
DRUGS = {"KALYDECO": "VRTX", "ORKAMBI": "VRTX", "TRIKAFTA": "VRTX", "EYLEA": "REGN", "DUPIXENT": "REGN",
         "TECFIDERA": "BIIB", "TYSABRI": "BIIB", "SPINRAZA": "BIIB", "XYREM": "JAZZ", "XYWAV": "JAZZ",
         "JAKAFI": "INCY", "TYVASO": "UTHR", "REMODULIN": "UTHR", "INGREZZA": "NBIX", "NUPLAZID": "ACAD",
         "EXONDYS 51": "SRPT", "CABOMETYX": "EXEL", "HUMIRA": "ABBV", "SKYRIZI": "ABBV", "RINVOQ": "ABBV",
         "ENBREL": "AMGN", "PROLIA": "AMGN", "ELIQUIS": "BMY", "OPDIVO": "BMY", "KEYTRUDA": "MRK",
         "TRULICITY": "LLY", "MOUNJARO": "LLY", "OZEMPIC": "NVO", "VIVITROL": "ALKS", "KORLYM": "CORT"}


def ghcn() -> None:
    end = pd.Timestamp.today().date().isoformat()
    jobs = [st for g in GROUPS.values() for st in g]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda st: get(GHCN.format(st=st, end=end), RAW / "ghcn" / f"{st}.csv"), jobs))
    for g, sts in GROUPS.items():
        parts = []
        for st in sts:
            d = pd.read_csv(RAW / "ghcn" / f"{st}.csv", parse_dates=["DATE"]).set_index("DATE")
            d = d[[c for c in ("PRCP", "SNOW", "TMAX", "TMIN") if c in d]].add_prefix(st + "_")
            parts.append(d)
        pd.concat(parts, axis=1).sort_index().to_csv(OUT / f"ghcn_{g}.csv", float_format="%.1f")


COFFEE_ISD = {"lavras": "83687099999", "franca": "83630099999", "araxa": "83579099999", "uberaba": "83576099999"}


def coffee_isd() -> None:
    """Brazil coffee-belt daily minimum of synoptic temperature readings (GHCN coverage there is too patchy)."""
    url = ("https://www.ncei.noaa.gov/access/services/data/v1?dataset=global-hourly&stations={st}"
           "&startDate={y}-01-01&endDate={y}-12-31&dataTypes=TMP&format=csv")
    jobs = [(n, st, y) for n, st in COFFEE_ISD.items() for y in range(1995, pd.Timestamp.today().year + 1)]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda j: get(url.format(st=j[1], y=j[2]), RAW / "isd_br" / f"{j[1]}_{j[2]}.csv"), jobs))
    cols = {}
    for n, st in COFFEE_ISD.items():
        parts = []
        for y in range(1995, pd.Timestamp.today().year + 1):
            p = RAW / "isd_br" / f"{st}_{y}.csv"
            d = pd.read_csv(p, usecols=["DATE", "TMP"], dtype=str).dropna()
            if d.empty:
                continue
            v = pd.to_numeric(d["TMP"].str.split(",").str[0], errors="coerce") / 10
            ok = d["TMP"].str.split(",").str[1].isin(list("01459")) & (v.abs() < 60)
            parts.append(pd.Series(v[ok].values, index=pd.to_datetime(d["DATE"][ok]).dt.normalize()).groupby(level=0).min())
        cols[n] = pd.concat(parts)
    pd.DataFrame(cols).sort_index().to_csv(OUT / "coffee_tmin_isd.csv", float_format="%.1f")


def pm25() -> None:
    frames = []
    for y in range(1999, pd.Timestamp.today().year + 1):
        p = get(f"https://aqs.epa.gov/aqsweb/airdata/daily_88101_{y}.zip", RAW / "epa" / f"pm25_{y}.zip")
        with zipfile.ZipFile(p) as z:
            d = pd.read_csv(z.open(z.namelist()[0]), usecols=["State Code", "County Code", "Date Local", "Arithmetic Mean"], dtype={"State Code": str})
        d = d[(d["State Code"].str.lstrip("0") == "36") & d["County Code"].isin([5, 47, 61, 81, 85])]
        frames.append(d.groupby("Date Local")["Arithmetic Mean"].mean())
    s = pd.concat(frames)
    s.index = pd.to_datetime(s.index)
    s.sort_index().rename("pm25").to_csv(OUT / "pm25_nyc.csv", float_format="%.2f")


def spc() -> None:
    base = "https://www.spc.noaa.gov/wcm/data/"
    out = {}
    for name, f in (("hail", "1955-2025_hail.csv.zip"), ("torn", "1950-2025_all_tornadoes.csv")):
        p = get(base + f, RAW / "spc" / f)
        if f.endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                d = pd.read_csv(z.open(z.namelist()[0]), usecols=["date", "mag"])
            d = d[d["mag"] >= 1.0]  # hail >= 1 inch
        else:
            d = pd.read_csv(p, usecols=["date"])
        out[name] = d.groupby(pd.to_datetime(d["date"], errors="coerce")).size()
    pd.DataFrame(out).fillna(0).astype(int).to_csv(OUT / "spc_daily.csv")


def hav(a, b) -> float:
    la1, lo1, la2, lo2 = map(radians, (*a, *b))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def misc() -> None:
    q = get("https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=1990-01-01&endtime="
            f"{pd.Timestamp.today().date()}&minmagnitude=5.5&minlatitude=20&maxlatitude=28&minlongitude=118&maxlongitude=125",
            RAW / "misc" / "quakes_tw.csv")
    d = pd.read_csv(q)
    d["km_to_fab"] = [min(hav((r.latitude, r.longitude), s) for s in FAB_SITES.values()) for r in d.itertuples()]
    d[["time", "latitude", "longitude", "depth", "mag", "km_to_fab"]].to_csv(OUT / "quakes_taiwan.csv", index=False)
    m = get("https://waterservices.usgs.gov/nwis/dv/?format=rdb&sites=07032000&parameterCd=00060"
            f"&startDT=1985-01-01&endDT={pd.Timestamp.today().date()}", RAW / "misc" / "memphis.rdb")
    r = pd.read_csv(m, sep="\t", comment="#").iloc[1:]
    pd.Series(pd.to_numeric(r.iloc[:, 3], errors="coerce").values, index=pd.to_datetime(r["datetime"]),
              name="discharge_cfs").to_csv(OUT / "memphis_flow.csv")
    for fid in ("DJFUELUSGULF", "DHHNGSP"):
        p = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fid}", RAW / "misc" / f"{fid}.csv")
        pd.read_csv(p).to_csv(OUT / f"fred_{fid}.csv", index=False)
    for name, url in (("cet", "https://www.metoffice.gov.uk/hadobs/hadcet/data/meantemp_monthly_totals.txt"),
                      ("ewp", "https://www.metoffice.gov.uk/hadobs/hadukp/data/monthly/HadEWP_monthly_totals.txt")):
        p = get(url, RAW / "misc" / f"{name}.txt")
        rows = [ln.split() for ln in p.read_text().splitlines() if ln.split() and ln.split()[0].isdigit() and len(ln.split()) >= 13]
        recs = [(f"{r[0]}-{i:02d}", float(v)) for r in rows for i, v in enumerate(r[1:13], 1) if float(v) > -99]
        pd.DataFrame(recs, columns=["month", name]).to_csv(OUT / f"uk_{name}.csv", index=False)


def nhtsa() -> None:
    c = get("https://static.nhtsa.gov/odi/ffdd/cmpl/FLAT_CMPL.zip", RAW / "cmpl.zip")
    make_to = {m: t for t, ms in MAKES.items() for m in ms}
    counts: dict = {}
    proc = subprocess.Popen(["unzip", "-p", str(c)], stdout=subprocess.PIPE)
    for line in io.TextIOWrapper(proc.stdout, encoding="latin-1", errors="replace"):
        f = line.split("\t")
        if len(f) < 17:
            continue
        t = make_to.get(f[3].strip().upper())
        if t and f[15][:4].isdigit():
            k = (t, f[15][:8])
            counts[k] = counts.get(k, 0) + 1
    proc.wait()
    d = pd.Series(counts).rename_axis(["ticker", "date"]).rename("complaints").reset_index()
    d.sort_values(["ticker", "date"]).to_csv(OUT / "nhtsa_complaints_daily.csv", index=False)
    recs = []
    for f in ("FLAT_RCL_PRE_2010.zip", "FLAT_RCL_POST_2010.zip"):
        p = get("https://static.nhtsa.gov/odi/ffdd/rcl/" + f, RAW / f.lower())
        with zipfile.ZipFile(p) as z, z.open(z.namelist()[0]) as fh:
            for line in io.TextIOWrapper(fh, encoding="latin-1", errors="replace"):
                x = line.split("\t")
                if len(x) < 17:
                    continue
                t = make_to.get(x[2].strip().upper())
                if t and x[10].strip() == "V":
                    recs.append((t, x[1].strip(), x[15][:8], int(x[11]) if x[11].strip().isdigit() else 0))
    r = pd.DataFrame(recs, columns=["ticker", "campno", "rcdate", "potaff"])
    r = r.groupby(["ticker", "campno"]).agg(rcdate=("rcdate", "min"), potaff=("potaff", "max")).reset_index()
    r.sort_values("rcdate").to_csv(OUT / "nhtsa_recalls.csv", index=False)


def faers() -> None:
    rows = []
    for drug, tic in DRUGS.items():
        q = urllib.parse.quote(f'patient.drug.openfda.brand_name:"{drug}"')
        for kind, extra in (("all", ""), ("death", "+AND+serious:1+AND+seriousnessdeath:1")):
            url = f"https://api.fda.gov/drug/event.json?search={q}{extra}&count=receivedate"
            p = RAW / "faers" / f"{drug}_{kind}.json"
            try:
                get(url, p)
            except RuntimeError:
                continue
            for r in json.loads(p.read_text()).get("results", []):
                rows.append((drug, tic, kind, r["time"], r["count"]))
            time.sleep(0.3)
    d = pd.DataFrame(rows, columns=["drug", "ticker", "kind", "date", "count"])
    d["month"] = d["date"].str[:6]
    d.groupby(["drug", "ticker", "kind", "month"])["count"].sum().reset_index().to_csv(OUT / "faers_monthly.csv", index=False)


def prices2() -> None:
    for s in TICKERS2:
        p = RAW / "px" / f"{s}.json"
        try:
            get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=0&period2=2000000000&interval=1d", p)
            r = json.loads(p.read_text())["chart"]["result"][0]
        except (RuntimeError, KeyError, TypeError, IndexError):
            print("no prices", s)
            continue
        q = r["indicators"]["quote"][0]
        adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
        idx = pd.to_datetime(r["timestamp"], unit="s").normalize()
        df = pd.DataFrame({"adj": adj}, index=idx).dropna()
        df = df[~df.index.duplicated(keep="last")]
        df.round(6).to_csv(OUT / f"px_{s.replace('^', '_').replace('=', '_')}.csv")


def main() -> None:
    for step in (prices2, misc, ghcn, coffee_isd, spc, pm25, faers, nhtsa):
        print("fetch2", step.__name__, flush=True)
        step()
