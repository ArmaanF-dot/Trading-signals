"""Data for batch 7 (all free and public, no personal data): extra EDGAR form types (proxy contests, issuer tender
offers), CPSC consumer-product recalls matched to listed companies, and the existing 8-K item table. Raw ->
data/wacky_raw, processed -> data/wacky_cache. Wikipedia pageviews were tried and are rate-limited from the
cloud container, so that idea was dropped."""
import json
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from edge.wacky.fetch import OUT, RAW, get
from edge.wacky.fetch5 import _bars, sec_get

FORMS7 = {"PREC14A", "DEFC14A", "SC TO-I"}
# CPSC recall title keyword (lower case, before the word "recall") -> ticker
RECALLERS = {
    "peloton": "PTON", "mattel": "MAT", "fisher-price": "MAT", "hasbro": "HAS", "graco": "NWL", "newell": "NWL",
    "whirlpool": "WHR", "kitchenaid": "WHR", "spectrum brands": "SPB", "hamilton beach": "HBB", "irobot": "IRBT",
    "traeger": "COOK", "weber": "WEBR", "yeti": "YETI", "vista outdoor": "VSTO", "gopro": "GPRO", "sonos": "SONO",
    "wayfair": "W", "target": "TGT", "walmart": "WMT", "costco": "COST", "home depot": "HD", "lowe's": "LOW",
    "best buy": "BBY", "kohl's": "KSS", "dollar tree": "DLTR", "dollar general": "DG", "big lots": "BIG",
    "williams-sonoma": "WSM", "pottery barn": "WSM", "west elm": "WSM", "lovesac": "LOVE", "stanley black": "SWK",
    "dewalt": "SWK", "black & decker": "SWK", "generac": "GNRC", "harley-davidson": "HOG", "polaris": "PII",
    "fitbit": "FIT", "apple": "AAPL", "dell": "DELL", "hp inc": "HPQ", "tesla": "TSLA", "callaway": "MODG",
    "nike": "NKE", "under armour": "UAA", "columbia sportswear": "COLM", "hanesbrands": "HBI", "gap": "GAP",
    "old navy": "GAP", "carter's": "CRI", "children's place": "PLCE", "kroger": "KR", "tractor supply": "TSCO",
    "dick's sporting": "DKS", "academy sports": "ASO", "cricut": "CRCT", "funko": "FNKO", "jakks": "JAKK",
    "tempur": "TPX", "sleep number": "SNBR", "purple innovation": "PRPL", "leggett": "LEG", "helen of troy": "HELE",
    "conair": "CNR", "keurig": "KDP", "instant brands": "IBRN", "ninja": "SN", "sharkninja": "SN", "dyson": "DYSON",
    "lg electronics": "LPL", "toro": "TTC", "scotts": "SMG", "briggs": "BGG", "husqvarna": "HUSQ-B.ST",
    "thule": "THULE.ST", "garmin": "GRMN", "logitech": "LOGI", "anker": "ANKER", "bose": "BOSE", "vizio": "VZIO",
    "lululemon": "LULU", "ikea": "IKEA", "rh": "RH", "bed bath": "BBBY", "chewy": "CHWY", "petco": "WOOF",
    "petsmart": "PETS", "bath & body": "BBWI", "victoria's secret": "VSCO", "ulta": "ULTA", "sally beauty": "SBH",
}


def edgar7() -> None:
    rows = []
    today = pd.Timestamp.today()
    for y in range(1994, today.year + 1):
        for q in range(1, 5):
            if pd.Timestamp(y, 3 * q - 2, 1) > today:
                break
            p = RAW / "edgar" / f"master_{y}Q{q}.zip"
            sec_get(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/master.zip", p)
            with zipfile.ZipFile(p) as z:
                txt = z.read(z.namelist()[0]).decode("latin-1")
            for line in txt.splitlines():
                f = line.split("|")
                if len(f) == 5 and f[2] in FORMS7 and f[0].isdigit():
                    rows.append((int(f[0]), f[2], f[3], f[4]))
    d = pd.DataFrame(rows, columns=["cik", "form", "date", "file"])
    t = json.loads((RAW / "edgar" / "company_tickers.json").read_text())
    tick = pd.DataFrame(t.values()).rename(columns={"cik_str": "cik"})[["cik", "ticker"]].drop_duplicates("cik")
    d = d.merge(tick, on="cik", how="left")
    d = d[d["ticker"].notna() & (d["date"] >= "2000-06-01")].drop_duplicates(["ticker", "form", "date"])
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
    pd.DataFrame(out).to_csv(OUT / "edgar_event_returns7.csv.gz", index=False, compression="gzip", float_format="%.5f")


def cpsc() -> None:
    rows = []

    def one(y):
        p = RAW / "cpsc" / f"{y}.json"
        get(f"https://www.saferproducts.gov/RestWebServices/Recall?format=json&RecallDateStart={y}-01-01&RecallDateEnd={y}-12-31", p)
        return json.loads(p.read_text())
    for y in range(2005, pd.Timestamp.today().year + 1):
        try:
            data = one(y)
        except (RuntimeError, ValueError):
            continue
        for r in data:
            title = (r.get("Title") or "")
            head = re.split(r"\brecall", title, maxsplit=1, flags=re.I)[0].lower()
            names = " ".join(str(r.get(k) or "").lower() for k in ("Manufacturers", "Importers"))
            hit = None
            for kw, tic in RECALLERS.items():
                if re.search(r"(^|[^a-z])" + re.escape(kw) + r"([^a-z]|$)", head) or re.search(r"(^|[^a-z])" + re.escape(kw) + r"([^a-z]|$)", names):
                    hit = tic
                    break
            if not hit:
                continue
            inj = str(r.get("Injuries") or "").lower()
            rows.append({"date": r["RecallDate"][:10], "ticker": hit, "title": title[:140],
                         "death": bool(re.search(r"\b(death|deaths|died|fatal|fatalit)", inj + " " + str(r.get("Description") or "").lower())),
                         "injury": bool(re.search(r"injur|burn|laceration|hospital|fire|choking", inj))})
    pd.DataFrame(rows).to_csv(OUT / "cpsc_recalls.csv", index=False)


def prices7() -> None:
    """Price files for the recall tickers. Only fetches missing ones (batch 1-6 files are never rewritten)."""
    syms = sorted({t for t in RECALLERS.values() if re.fullmatch(r"[A-Z]{1,5}", t)} | {"SPY", "IWM"})
    for s in syms:
        f = OUT / f"px_{s}.csv"
        if f.exists():
            continue
        b = _bars(s)
        if len(b):
            b.rename("adj").round(6).to_frame().to_csv(f)
        else:
            print("no prices", s)


def main() -> None:
    for f in (prices7, cpsc, edgar7):
        t = time.time()
        f()
        print(f.__name__, f"{time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
