"""Odd-lot tender offers: data. EDGAR quarterly master indexes give every issuer tender offer (form SC TO-I) and its
amendments (SC TO-I/A). For each offer by a company with a ticker we read the start of the filing (the offer to
purchase), keep the ones that give holders of fewer than 100 shares priority, and pull out the price (fixed, or the
range of a Dutch auction) and the expiry date. The last amendment gives the final price and whether larger holders
were scaled back. Prices are Yahoo daily closes (not dividend-adjusted). Raw -> data/wacky_raw, table ->
data/oddlot/offers.csv. All free and public."""
import html
import json
import re
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

from edge.wacky.fetch import RAW, get
from edge.wacky.fetch5 import SEC_UA, sec_get

OUT = Path("data/oddlot")
HEAD_BYTES = 900_000
NUM = r"\$\s?([\d,]+(?:\.\d+)?)"
DATE = r"((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4})"
RANGE = [re.compile(rf"not (?:be )?(?:greater|more|higher) than {NUM}[^$]{{0,60}}?(?:less|lower) than {NUM}", re.I),
         re.compile(rf"not (?:be )?(?:less|lower) than {NUM}[^$]{{0,60}}?(?:greater|more|higher) than {NUM}", re.I)]
FIXED = re.compile(rf"(?:at a|for a|a) (?:cash )?(?:purchase )?price of {NUM}\s+per\s+share", re.I)
EXPIRY = re.compile(rf"expires?[^.]{{0,160}}?{DATE}", re.I)
FINAL = re.compile(rf"(?:accepted for (?:purchase|payment)|purchased?|repurchased?)[^.]{{0,220}}?(?:at a|for a)? ?(?:purchase |final )?price of {NUM}", re.I)
PRIORITY = re.compile(r"odd lots?[^.]{0,250}(?:priority|preference|first|before|without proration|not be subject to proration)"
                      r"|(?:priority|preference|first)[^.]{0,150}odd lots?", re.I)
PRORATION = re.compile(r"proration factor|pro ?rat(?:ed|ion)[^.]{0,80}(?:approximately|of)\s+[\d.]+\s?%", re.I)


def _f(x: str) -> float:
    return float(x.replace(",", ""))


def index() -> pd.DataFrame:
    rows = []
    today = pd.Timestamp.today()
    for y in range(2001, today.year + 1):
        for q in range(1, 5):
            if pd.Timestamp(y, 3 * q - 2, 1) > today:
                break
            p = RAW / "edgar" / f"master_{y}Q{q}.zip"
            sec_get(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/master.zip", p)
            with zipfile.ZipFile(p) as z:
                txt = z.read(z.namelist()[0]).decode("latin-1")
            for line in txt.splitlines():
                f = line.split("|")
                if len(f) == 5 and f[2] in ("SC TO-I", "SC TO-I/A") and f[0].isdigit():
                    rows.append((int(f[0]), f[1], f[2], f[3], f[4]))
    d = pd.DataFrame(rows, columns=["cik", "name", "form", "date", "file"])
    sec_get("https://www.sec.gov/files/company_tickers.json", RAW / "edgar" / "company_tickers.json")
    t = json.loads((RAW / "edgar" / "company_tickers.json").read_text())
    tick = pd.DataFrame(t.values()).rename(columns={"cik_str": "cik"})[["cik", "ticker"]].drop_duplicates("cik")
    return d.merge(tick, on="cik", how="left")


def head(file: str) -> str:
    """First part of a filing as plain text (tags stripped), cached."""
    p = RAW / "oddlot" / (file.replace("/", "_") + ".head")
    if not (p.exists() and p.stat().st_size > 0):
        p.parent.mkdir(parents=True, exist_ok=True)
        for i in range(5):
            r = requests.get("https://www.sec.gov/Archives/" + file, headers={**SEC_UA, "Range": f"bytes=0-{HEAD_BYTES}"}, timeout=120)
            if r.status_code in (200, 206):
                p.write_bytes(r.content[:HEAD_BYTES])
                time.sleep(0.12)
                break
            time.sleep(2 * (i + 1))
        else:
            return ""
    t = p.read_bytes().decode("latin-1")
    t = re.sub(r"<[^>]{0,2000}>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t).replace("\xa0", " "))


def terms(t: str) -> dict:
    out = {"odd_lot": bool(PRIORITY.search(t) and re.search(r"fewer than 100 shares|less than 100 shares", t, re.I))}
    m = min((m for m in (rx.search(t) for rx in RANGE) if m), key=lambda m: m.start(), default=None)
    if m and _f(m.group(1)) != _f(m.group(2)):
        a, b = _f(m.group(1)), _f(m.group(2))
        out.update(kind="dutch", lo=min(a, b), hi=max(a, b))
    else:
        m = FIXED.search(t)
        if m:
            out.update(kind="fixed", lo=_f(m.group(1)), hi=_f(m.group(1)))
    m = EXPIRY.search(t)
    if m:
        out["expiry"] = pd.to_datetime(m.group(1), errors="coerce")
    return out


def bars(sym: str) -> pd.Series:
    """Yahoo daily close as it traded on the day: Yahoo adjusts closes for later splits, so that is undone here
    (an offer price in a filing has to be compared with the price people actually paid). No dividend adjustment."""
    p = RAW / "px_split" / f"{sym}.json"
    try:
        get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1=0&period2=2000000000&interval=1d&events=split", p, tries=3)
        r = json.loads(p.read_text())["chart"]["result"][0]
        s = pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float).dropna()
        s = s[~s.index.duplicated(keep="last")]
        for sp in (r.get("events", {}).get("splits") or {}).values():
            if sp.get("denominator"):
                s[s.index < pd.Timestamp(sp["date"], unit="s").normalize()] *= sp["numerator"] / sp["denominator"]
        return s
    except (RuntimeError, KeyError, TypeError, IndexError, ValueError):
        return pd.Series(dtype=float)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    idx = index()
    idx["date"] = pd.to_datetime(idx["date"])
    first = idx[(idx["form"] == "SC TO-I") & idx["ticker"].notna()].sort_values("date")
    amend = idx[idx["form"] == "SC TO-I/A"]
    print(f"SC TO-I filings: {(idx['form'] == 'SC TO-I').sum()}, with a current ticker: {len(first)}")
    with ThreadPoolExecutor(4) as ex:
        heads = list(ex.map(head, first["file"]))
    rows = []
    for r, t in zip(first.itertuples(), heads):
        tm = terms(t)
        if not tm.get("odd_lot") or "lo" not in tm:
            continue
        a = amend[(amend["cik"] == r.cik) & (amend["date"] > r.date) & (amend["date"] <= r.date + pd.Timedelta(days=120))]
        row = {"ticker": r.ticker, "cik": r.cik, "name": r.name, "filed": r.date.date(), "file": r.file, **tm,
               "n_amend": len(a), "final_px": None, "prorated": None, "last_amend": None}
        if len(a):
            last = a.sort_values("date").iloc[-1]
            ft = head(last["file"])
            m = FINAL.search(ft)
            row.update(last_amend=last["date"].date(), final_px=_f(m.group(1)) if m else None,
                       prorated=bool(PRORATION.search(ft)), terminated=bool(re.search(r"terminat(?:ed|ion of) the (?:tender )?offer|withdr(?:awn|ew) the (?:tender )?offer", ft, re.I)))
        rows.append(row)
    d = pd.DataFrame(rows)
    syms = sorted({t.replace(".", "-") for t in d["ticker"]})
    with ThreadPoolExecutor(6) as ex:
        px = dict(zip(syms, ex.map(bars, syms)))
    out = []
    for r in d.to_dict("records"):
        s = px.get(r["ticker"].replace(".", "-"))
        dt = pd.Timestamp(r["filed"])
        if s is None or s.empty:
            continue
        i = s.index.searchsorted(dt + pd.Timedelta(hours=12))  # first close after the filing day
        if i >= len(s) or i < 1 or (s.index[i] - dt).days > 7:
            continue
        if not 0.7 <= r["lo"] / s.iloc[i - 1] <= 1.4:  # a spin-off, foreign listing or mis-read price: drop
            continue
        if pd.notna(r["final_px"]) and not r["lo"] - 0.005 <= r["final_px"] <= r["hi"] + 0.005:
            r["final_px"] = None
        r.update(entry_date=s.index[i].date(), pre=s.iloc[i - 1], entry=s.iloc[i])
        ex_ = pd.Timestamp(r["expiry"]) if pd.notna(r.get("expiry")) else dt + pd.Timedelta(days=30)
        j = min(s.index.searchsorted(ex_ + pd.Timedelta(days=10)), len(s) - 1)
        r.update(px_after=s.iloc[j], px_after_date=s.index[j].date())
        out.append(r)
    pd.DataFrame(out).to_csv(OUT / "offers.csv", index=False)
    print(f"odd-lot offers with terms: {len(d)}, priced: {len(out)}")


if __name__ == "__main__":
    main()
