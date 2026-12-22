"""Live odd-lot tender offers (info only, never a trade instruction). Each weekday this re-reads EDGAR's current and
previous quarter index, finds issuer tender offers (SC TO-I) filed in the last 60 days by companies with a ticker,
reads their terms and compares the lowest offer price with the latest close. Offers are logged once (frozen terms and
first-seen gap) in data/oddlot/watch_log.csv; signals/odd_lot_tenders.md lists the ones still open.
Study and limits: reports/oddlot_study.md. The terms are read by pattern matching, so check the filing before acting."""
import json
from pathlib import Path

import pandas as pd
import requests

from edge.oddlot.fetch import bars, head, terms
from edge.wacky.fetch5 import SEC_UA

LOG = Path("data/oddlot/watch_log.csv")
MD = Path("signals/odd_lot_tenders.md")
COLS = ["filed", "ticker", "name", "kind", "lo", "hi", "expiry", "first_seen", "px_first", "gap_first", "url"]
SHARES = 99


def recent(today: pd.Timestamp) -> pd.DataFrame:
    rows = []
    cur = pd.Period(today, freq="Q")
    for p in (cur - 1, cur):
        r = requests.get(f"https://www.sec.gov/Archives/edgar/full-index/{p.year}/QTR{p.quarter}/master.idx", headers=SEC_UA, timeout=120)
        if r.status_code != 200:
            continue
        for line in r.text.splitlines():
            f = line.split("|")
            if len(f) == 5 and f[0].isdigit() and f[2] == "SC TO-I":
                rows.append((int(f[0]), f[1], f[3], f[4]))
    d = pd.DataFrame(rows, columns=["cik", "name", "filed", "file"])
    t = json.loads(requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_UA, timeout=60).text)
    tick = {v["cik_str"]: v["ticker"] for v in reversed(list(t.values()))}
    d["ticker"] = d["cik"].map(tick)
    d["filed"] = pd.to_datetime(d["filed"])
    return d[d["ticker"].notna() & (d["filed"] >= today - pd.Timedelta(days=60))]


def is_open(r, today: pd.Timestamp) -> bool:
    exp = pd.to_datetime(r["expiry"], errors="coerce")
    filed = pd.Timestamp(r["filed"])
    if pd.notna(exp) and filed < exp < filed + pd.Timedelta(days=120):
        return exp >= today
    return filed >= today - pd.Timedelta(days=30)


def render(log: pd.DataFrame, px: dict, today: pd.Timestamp) -> str:
    L = ["# Odd-lot tender offers: live list", "",
         "Info only. Companies buying back their own shares that take holders of fewer than 100 shares in full. "
         "A positive gap means the lowest price the company can pay is above the latest close. In the study "
         "(reports/oddlot_study.md) gaps of 1% or more made about $89 a deal on 99 shares. Terms are read from the "
         "filing by pattern matching: open the filing and check the price, the expiry, the odd-lot wording, the "
         "conditions and your broker's deadline before doing anything.", "",
         f"Updated {today.date()}. Offers logged: {len(log)}.", "",
         "| Filed | Ticker | Type | Offer price | Latest close | Gap now | On 99 shares | Expiry read | Filing |", "|---|---|---|---|---|---|---|---|---|"]
    n = 0
    for r in log.sort_values("filed", ascending=False).to_dict("records"):
        if not is_open(r, today):
            continue
        p = px.get(r["ticker"])
        gap = r["lo"] / p - 1 if p else None
        price = f"{r['lo']:.2f}" if r["kind"] == "fixed" else f"{r['lo']:.2f} to {r['hi']:.2f}"
        px_s = "" if not p else f"{p:.2f}"
        gap_s = "" if gap is None else f"{gap:+.1%}"
        usd_s = "" if gap is None else f"${SHARES * (r['lo'] - p):,.0f}"
        exp_s = "" if pd.isna(r["expiry"]) else r["expiry"]
        L.append("| " + " | ".join([str(r["filed"]), r["ticker"], r["kind"], price, px_s, gap_s, usd_s, str(exp_s), f"[link]({r['url']})"]) + " |")
        n += 1
    if not n:
        L.append("| | none open | | | | | | | |")
    return "\n".join(L) + "\n"


def main() -> None:
    today = pd.Timestamp.today().normalize()
    log = pd.read_csv(LOG, dtype={"expiry": str}) if LOG.exists() else pd.DataFrame(columns=COLS)
    seen = set(log["url"])
    new = []
    for r in recent(today).itertuples():
        url = "https://www.sec.gov/Archives/" + r.file
        if url in seen:
            continue
        tm = terms(head(r.file))
        if not tm.get("odd_lot") or "lo" not in tm:
            continue
        s = bars(r.ticker.replace(".", "-"))
        p = float(s.iloc[-1]) if len(s) else None
        if p is None or not 0.7 <= tm["lo"] / p <= 1.4:
            continue
        exp = tm.get("expiry")
        if exp is not None and not r.filed < exp < r.filed + pd.Timedelta(days=120):
            exp = None  # a date from elsewhere in the filing, not the expiry
        new.append({"filed": r.filed.date(), "ticker": r.ticker, "name": r.name, "kind": tm["kind"], "lo": tm["lo"], "hi": tm["hi"],
                    "expiry": "" if exp is None or pd.isna(exp) else str(exp.date()), "first_seen": today.date(),
                    "px_first": round(p, 4), "gap_first": round(tm["lo"] / p - 1, 4), "url": url})
    if new:
        log = pd.concat([log, pd.DataFrame(new)], ignore_index=True)
    log["filed"] = log["filed"].astype(str)
    px = {}
    for r in log.to_dict("records"):
        if is_open(r, today):
            s = bars(r["ticker"].replace(".", "-"))
            px[r["ticker"]] = float(s.iloc[-1]) if len(s) else None
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log[COLS].to_csv(LOG, index=False)
    MD.write_text(render(log, px, today))
    print(f"new offers logged: {len(new)}; total {len(log)}")
    print(MD.read_text())


if __name__ == "__main__":
    main()
