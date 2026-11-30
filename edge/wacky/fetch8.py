"""Data for batch 8 (UK and European public data, no personal data): UK Contracts Finder award notices naming
listed suppliers (OCDS API), HM Land Registry Price Paid monthly sales counts (aggregate only, no addresses kept),
German power data (SMARD, Bundesnetzagentur), Danish wind generation (Energi Data Service), UK wind/gust at
airports (NOAA ISD) and Yahoo prices. Raw -> data/wacky_raw, processed -> data/wacky_cache."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from edge.wacky.fetch import OUT, RAW, UA

CF = "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search"
# supplier-name regex -> Yahoo ticker (listed UK government suppliers)
SUPPLIERS = {r"\bserco\b": "SRP.L", r"\bcapita\b": "CPI.L", r"\bmitie\b": "MTO.L", r"\bbabcock\b": "BAB.L",
             r"\bbalfour beatty\b": "BBY.L", r"\bkier\b": "KIE.L", r"\bmorgan sindall\b": "MGNS.L",
             r"\bcostain\b": "COST.L", r"\bgalliford\b": "GFRD.L", r"\bbae systems\b": "BA.L", r"\bqinetiq\b": "QQ.L",
             r"\bchemring\b": "CHG.L", r"\bmears\b": "MER.L", r"\bcomputacenter\b": "CCC.L", r"\bsoftcat\b": "SCT.L",
             r"\bkainos\b": "KNOS.L", r"\bncc group\b": "NCC.L", r"\bg4s\b": "GFS.L", r"\bcompass group\b": "CPG.L",
             r"\bricardo\b": "RCDO.L", r"\brolls[- ]royce\b": "RR.L", r"\bultra electronics\b": "ULE.L",
             r"\bcobham\b": "COB.L", r"\bmeggitt\b": "MGGT.L", r"\bvistry\b": "VTY.L", r"\bwilliam hill\b": "WMH.L",
             r"\bpageGroup\b".lower(): "PAGE.L", r"\bhays\b": "HAS.L", r"\bnational express\b": "NEX.L",
             r"\bfirstgroup\b|\bfirst group\b": "FGP.L", r"\bstagecoach\b": "SGC.L", r"\bgo-ahead\b": "GOG.L",
             r"\bsevern trent\b": "SVT.L", r"\bunited utilities\b": "UU.L", r"\bpennon\b": "PNN.L",
             r"\bbt group\b|\bbritish telecommunications\b": "BT-A.L", r"\bvodafone\b": "VOD.L"}
RX = {re.compile(k, re.I): v for k, v in SUPPLIERS.items()}


def cf_week(start: pd.Timestamp) -> list[dict]:
    p = RAW / "cf" / f"{start:%Y%m%d}.json"
    if p.exists():
        return json.loads(p.read_text())
    out, url = [], None
    params = {"publishedFrom": f"{start:%Y-%m-%d}", "publishedTo": f"{start + pd.Timedelta(days=6):%Y-%m-%d}",
              "stages": "award", "limit": 100}
    for _ in range(80):
        for t in range(5):
            try:
                r = requests.get(url or CF, params=None if url else params, headers=UA, timeout=90)
                if r.status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(4 * (t + 1))
        else:
            raise RuntimeError(f"cf failed {start}")
        j = r.json()
        for rel in j.get("releases", []):
            for a in rel.get("awards", []):
                for s in a.get("suppliers", []):
                    nm = s.get("name") or ""
                    for rx, tic in RX.items():
                        if rx.search(nm):
                            out.append({"ticker": tic, "supplier": nm, "published": a.get("datePublished") or rel["date"],
                                        "value": (a.get("value") or {}).get("amount"),
                                        "buyer": (rel.get("buyer") or {}).get("name"),
                                        "cpv": ((rel.get("tender") or {}).get("classification") or {}).get("description")})
        url = (j.get("links") or {}).get("next")
        if not url or not j.get("releases"):
            break
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out))
    return out


def contracts(first: str = "2016-01-04") -> None:
    weeks = list(pd.date_range(first, pd.Timestamp.today(), freq="7D"))
    def one(w):
        try:
            return cf_week(w)
        except RuntimeError as e:
            print(e, flush=True)
            return []
    rows = []
    with ThreadPoolExecutor(10) as ex:
        for i, r in enumerate(ex.map(one, weeks)):
            rows += r
            if i % 25 == 0:
                print("cf", i, len(weeks), len(rows), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "cf_awards_listed.csv", index=False)


HOUSING = ["BDEV.L", "PSN.L", "TW.L", "BKG.L", "VTY.L", "CRST.L", "RDW.L", "BWY.L", "SVS.L", "FOXT.L", "LRE.L", "^FTMC", "^FTSE", "^FTAS"]
INSURERS = ["DLG.L", "ADM.L", "AV.L", "HSX.L", "RSA.L", "LGEN.L", "PHNX.L"]
EU = ["RWE.DE", "EOAN.DE", "ORSTED.CO", "VWS.CO", "SSE.L", "ENR.DE", "^GDAXI", "^STOXX50E", "EXV1.DE", "^N100"]
BATCH_PX = sorted(set(HOUSING + INSURERS + EU + list(SUPPLIERS.values())))


def prices8() -> None:
    import urllib.parse
    from edge.wacky.fetch import get
    for s in BATCH_PX:
        out = OUT / f"px_{s.replace('^', '_').replace('=', '_')}.csv"
        if out.exists():
            continue
        p = RAW / "px" / f"{s}.json"
        try:
            get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=0&period2=2000000000&interval=1d", p, tries=2)
            r = json.loads(p.read_text())["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
            idx = pd.to_datetime(r["timestamp"], unit="s").normalize()
            df = pd.DataFrame({"adj": adj}, index=idx).dropna()
            df[~df.index.duplicated(keep="last")].round(6).to_csv(out)
        except Exception:  # noqa: BLE001
            print("no prices", s, flush=True)


def pricepaid() -> None:
    """Monthly counts of residential-style sales from the Price Paid files (aggregate only; no addresses kept):
    all sales, sales of 1m+ pounds, and the London share."""
    import csv
    import io
    rows = []
    for y in range(2005, pd.Timestamp.today().year + 1):
        url = f"https://price-paid-data.publicdata.landregistry.gov.uk/pp-{y}.csv"
        for t in range(4):
            try:
                r = requests.get(url, stream=True, timeout=600, headers=UA)
                if r.status_code != 200:
                    raise requests.RequestException(str(r.status_code))
                rd = csv.reader(l.decode("utf-8") for l in r.iter_lines() if l)
                cnt = {}
                for f in rd:
                    m = f[2][:7]
                    c = cnt.setdefault(m, [0, 0, 0, 0])
                    c[0] += 1
                    if int(f[1]) >= 1_000_000:
                        c[1] += 1
                    if f[13] == "GREATER LONDON":
                        c[2] += 1
                    if f[4] in ("D", "S", "T", "F") and f[6] == "F" or True:
                        c[3] += 1 if f[5] == "Y" else 0  # new-build
                for m, c in cnt.items():
                    rows.append({"month": m, "sales": c[0], "million_plus": c[1], "london": c[2], "newbuild": c[3]})
                print("pp", y, flush=True)
                break
            except Exception as e:  # noqa: BLE001
                print("pp retry", y, e, flush=True)
                time.sleep(10)
    d = pd.DataFrame(rows).groupby("month").sum().reset_index()
    d.to_csv(OUT / "pricepaid_monthly.csv", index=False)


SMARD = {"wind_on": 4067, "wind_off": 1225, "solar": 4068, "load": 410, "price": 4169}


def smard() -> None:
    base = "https://www.smard.de/app/chart_data"
    out = {}
    for name, fid in SMARD.items():
        region = "DE-LU" if name == "price" else "DE"
        ts = requests.get(f"{base}/{fid}/{region}/index_hour.json", headers=UA, timeout=60).json()["timestamps"]
        def one(t):
            for k in range(4):
                try:
                    r = requests.get(f"{base}/{fid}/{region}/{fid}_{region}_hour_{t}.json", headers=UA, timeout=60)
                    if r.status_code == 200:
                        return r.json()["series"]
                except requests.RequestException:
                    pass
                time.sleep(3)
            return []
        with ThreadPoolExecutor(6) as ex:
            ch = list(ex.map(one, [t for t in ts if t >= 1420070400000]))
        s = pd.Series({pd.to_datetime(a, unit="ms"): b for c in ch for a, b in c if b is not None})
        out[name] = s
        print("smard", name, len(s), flush=True)
    pd.DataFrame(out).sort_index().to_csv(OUT / "smard_hourly.csv.gz")


ISD_ST = {"lhr": "03772099999", "man": "03334099999", "abz": "03091099999", "bhx": "03534099999", "edi": "03160099999"}


def isd_wind() -> None:
    from edge.wacky.fetch import get
    rows = []
    for k, st in ISD_ST.items():
        def one(y):
            p = RAW / "isdwind" / f"{k}_{y}.csv"
            try:
                get(f"https://www.ncei.noaa.gov/access/services/data/v1?dataset=global-hourly&stations={st}&startDate={y}-01-01&endDate={y}-12-31&dataTypes=WND,OC1&format=csv", p, tries=2)
            except RuntimeError:
                return None
            d = pd.read_csv(p, dtype=str)
            if "WND" not in d:
                return None
            t = pd.to_datetime(d["DATE"])
            ws = pd.to_numeric(d["WND"].str.split(",").str[3], errors="coerce") / 10
            ws = ws.where(ws < 90)
            g = pd.to_numeric(d["OC1"].str.split(",").str[0], errors="coerce") / 10 if "OC1" in d else pd.Series(float("nan"), index=d.index)
            g = g.where(g < 90)
            x = pd.DataFrame({"d": t.dt.normalize(), "ws": ws, "gust": g}).groupby("d").max()
            x["station"] = k
            return x.reset_index()
        with ThreadPoolExecutor(4) as ex:
            rows += [r for r in ex.map(one, range(1990, pd.Timestamp.today().year + 1)) if r is not None]
        print("isd", k, flush=True)
    pd.concat(rows).to_csv(OUT / "uk_storm_daily.csv", index=False)


if __name__ == "__main__":
    import sys
    {"contracts": contracts, "prices": prices8, "pricepaid": pricepaid, "smard": smard, "isd": isd_wind}[sys.argv[1]]()


def main() -> None:
    for f in (prices8, smard, isd_wind, pricepaid, contracts):
        t = time.time()
        f()
        print(f.__name__, f"{time.time() - t:.0f}s", flush=True)
