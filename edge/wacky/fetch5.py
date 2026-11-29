"""Data for batch 5: regulatory filings and government records (EDGAR quarterly master indexes, USASpending
contract obligations, Federal Register proposed rules). Raw -> data/wacky_raw, processed -> data/wacky_cache.
SEC asks for a descriptive User-Agent: set SEC_USER_AGENT (falls back to a generic research UA)."""
import io
import json
import os
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from edge.wacky.fetch import OUT, RAW, get

SEC_UA = {"User-Agent": " ".join((os.environ.get("SEC_USER_AGENT") or "trading-signals-research admin@example.org").split())}
FORMS = {"NT 10-K", "NT 10-Q", "UPLOAD", "SC 13D", "S-1", "F-1", "S-3", "S-3ASR", "10-K", "15-12G", "15-15D"}
CONTRACTORS = {"LMT": "LOCKHEED MARTIN", "RTX": "RAYTHEON", "GD": "GENERAL DYNAMICS", "NOC": "NORTHROP GRUMMAN",
               "BA": "BOEING", "LHX": "L3HARRIS", "HII": "HUNTINGTON INGALLS", "LDOS": "LEIDOS", "SAIC": "SCIENCE APPLICATIONS",
               "BAH": "BOOZ ALLEN HAMILTON", "CACI": "CACI", "KBR": "KBR", "PSN": "PARSONS", "TXT": "TEXTRON",
               "MRCY": "MERCURY SYSTEMS", "KTOS": "KRATOS", "AVAV": "AEROVIRONMENT", "BWXT": "BWX TECHNOLOGIES",
               "OSK": "OSHKOSH", "MANT": "MANTECH", "HON": "HONEYWELL", "GE": "GENERAL ELECTRIC"}
AGENCIES = {"environmental-protection-agency": "XLE", "food-and-drug-administration": "XBI",
            "federal-communications-commission": "IYZ", "consumer-financial-protection-bureau": "KRE",
            "securities-and-exchange-commission": "IAI", "federal-energy-regulatory-commission": "XLU"}


def sec_get(url: str, path):
    if path.exists() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    for i in range(5):
        r = requests.get(url, headers=SEC_UA, timeout=120)
        if r.status_code == 200:
            path.write_bytes(r.content)
            time.sleep(0.15)
            return path
        time.sleep(2 * (i + 1))
    raise RuntimeError(url)


def edgar() -> None:
    rows = []
    today = pd.Timestamp.today()
    for y in range(1994, today.year + 1):
        for q in range(1, 5):
            if pd.Timestamp(y, 3 * q - 2, 1) > today:
                break
            p = sec_get(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/master.zip", RAW / "edgar" / f"master_{y}Q{q}.zip")
            with zipfile.ZipFile(p) as z:
                txt = z.read(z.namelist()[0]).decode("latin-1")
            for line in txt.splitlines():
                f = line.split("|")
                if len(f) == 5 and f[2] in FORMS:
                    rows.append((int(f[0]) if f[0].isdigit() else None, f[2], f[3], f[4]))
    d = pd.DataFrame(rows, columns=["cik", "form", "date", "file"]).dropna()
    d["cik"] = d["cik"].astype(int)
    t = json.loads(sec_get("https://www.sec.gov/files/company_tickers.json", RAW / "edgar" / "company_tickers.json").read_text())
    tick = pd.DataFrame(t.values()).rename(columns={"cik_str": "cik"})[["cik", "ticker"]].drop_duplicates("cik")
    d = d.merge(tick, on="cik", how="left")
    d.to_csv(OUT / "edgar_forms.csv.gz", index=False, compression="gzip")


def contracts() -> None:
    rows = []
    for tic, name in CONTRACTORS.items():
        p = RAW / "usaspending" / f"{tic}.json"
        if not p.exists():
            body = {"group": "month", "filters": {"recipient_search_text": [name], "award_type_codes": ["A", "B", "C", "D"],
                                                  "time_period": [{"start_date": "2007-10-01", "end_date": str(pd.Timestamp.today().date())}]}}
            for i in range(4):
                try:
                    r = requests.post("https://api.usaspending.gov/api/v2/search/spending_over_time/", json=body, timeout=180)
                    if r.status_code == 200:
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text(r.text)
                        break
                except requests.RequestException:
                    pass
                time.sleep(5 * (i + 1))
        if not p.exists():
            continue
        for x in json.loads(p.read_text())["results"]:
            fy, m = int(x["time_period"]["fiscal_year"]), int(x["time_period"]["month"])
            cal_m = (m + 9 - 1) % 12 + 1
            cal_y = fy - 1 if m <= 3 else fy
            rows.append((tic, f"{cal_y}-{cal_m:02d}", x["aggregated_amount"]))
    pd.DataFrame(rows, columns=["ticker", "month", "obligations"]).to_csv(OUT / "usaspending_contractors.csv", index=False)


def fedreg() -> None:
    months = pd.period_range("2000-01", pd.Timestamp.today().to_period("M") - 1, freq="M")
    def one(args):
        ag, m = args
        q = urllib.parse.urlencode({"per_page": 1, "conditions[type][]": "PRORULE", "conditions[agencies][]": ag,
                                    "conditions[publication_date][gte]": m.start_time.date(), "conditions[publication_date][lte]": m.end_time.date()})
        p = RAW / "fedreg" / f"{ag}_{m}.json"
        try:
            get(f"https://www.federalregister.gov/api/v1/documents.json?{q}", p)
            return ag, str(m), json.loads(p.read_text()).get("count", 0)
        except RuntimeError:
            return ag, str(m), None
    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(one, [(a, m) for a in AGENCIES for m in months]))
    pd.DataFrame(rows, columns=["agency", "month", "proposed_rules"]).to_csv(OUT / "fedreg_prorules.csv", index=False)


def prices5(tickers: list[str]) -> None:
    from edge.wacky import fetch2
    old = fetch2.TICKERS2
    fetch2.TICKERS2 = tickers
    try:
        fetch2.prices2()
    finally:
        fetch2.TICKERS2 = old


def main() -> None:
    edgar()
    contracts()
    fedreg()
    prices5(list(CONTRACTORS) + list(set(AGENCIES.values())) + ["IWM", "^RUT"])
    event_returns()


EVENT_FORMS = ["NT 10-K", "NT 10-Q", "SC 13D", "S-3", "15-12G", "15-15D", "UPLOAD"]


def _bars(sym: str) -> pd.Series:
    p = RAW / "px" / f"{sym}.json"
    try:
        get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1=0&period2=2000000000&interval=1d", p, tries=3)
        r = json.loads(p.read_text())["chart"]["result"][0]
        adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
        s = pd.Series(adj, index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float).dropna()
        return s[~s.index.duplicated(keep="last")]
    except (RuntimeError, KeyError, TypeError, IndexError, ValueError):
        return pd.Series(dtype=float)


def event_returns() -> None:
    """Forward and trailing returns around every EDGAR event of interest for companies with a current ticker.
    Only this small table is committed; the thousands of price files stay in data/wacky_raw."""
    d = pd.read_csv(OUT / "edgar_forms.csv.gz")
    d = d[d["ticker"].notna() & d["form"].isin(EVENT_FORMS) & (d["date"] >= "2000-06-01")]
    d = d.drop_duplicates(["ticker", "form", "date", "file"])
    syms = sorted({t.replace(".", "-") for t in d["ticker"]})
    with ThreadPoolExecutor(6) as ex:
        bars = dict(zip(syms, ex.map(_bars, syms)))
    spy = _bars("SPY")
    out = []
    for r in d.itertuples():
        s = bars.get(r.ticker.replace(".", "-"))
        if s is None or len(s) < 130:
            continue
        dt = pd.Timestamp(r.date)
        i = s.index.searchsorted(dt + pd.Timedelta(hours=12))
        if i >= len(s) or (s.index[i] - dt).days > 7 or i < 121:
            continue
        e = s.index[i]
        row = {"ticker": r.ticker, "cik": r.cik, "form": r.form, "date": r.date, "entry": e.date(),
               "px": s.iloc[i], "prior120": s.iloc[i - 1] / s.iloc[i - 121] - 1}
        j = spy.index.searchsorted(e)
        for h in (20, 60):
            row[f"r{h}"] = s.iloc[i + h] / s.iloc[i] - 1 if i + h < len(s) else None
            row[f"spy{h}"] = spy.iloc[j + h] / spy.iloc[j] - 1 if j + h < len(spy) and spy.index[j] == e else None
        out.append(row)
    pd.DataFrame(out).to_csv(OUT / "edgar_event_returns.csv.gz", index=False, compression="gzip", float_format="%.5f")
