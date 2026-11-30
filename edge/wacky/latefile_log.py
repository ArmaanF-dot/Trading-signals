"""Weekly forward log of the late-filing + SEC comment letter lead (PR #74). Info only, never a trade instruction.

Rule fixed by the study (reports/wacky_study_5.md):
  * a company files NT 10-K or NT 10-Q (its first in 180 days),
  * and SEC published a comment letter (form UPLOAD) on the same company in the 365 days before,
  * and it has a current ticker with a price of at least $1 at entry (first close after the filing date).
  The study found these stocks lagged the typical filer by ~6% over 60 trading days (2014-26 hold-out).

Each run (Mondays) re-reads EDGAR's current and previous quarter master index, logs new qualifying events (frozen
once logged) and fills the 60-trading-day return of the stock, IWM and SPY once it has happened.
Writes data/wacky/latefile_log.csv and signals/late_filing.md.
"""
import io
import json
import urllib.parse
from pathlib import Path

import pandas as pd
import requests

from edge.wacky.fetch import OUT
from edge.wacky.fetch5 import SEC_UA

LOG = Path("data/wacky/latefile_log.csv")
MD = Path("signals/late_filing.md")
START = pd.Timestamp("2026-10-01")  # forward period: after the study data
H = 60
COLS = ["date", "form", "cik", "ticker", "entry", "px", "letter_date", "r60", "iwm60", "spy60", "vs_iwm_60"]


def quarter_index(y: int, q: int) -> pd.DataFrame:
    r = requests.get(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/master.idx", headers=SEC_UA, timeout=120)
    if r.status_code != 200:
        return pd.DataFrame(columns=["cik", "form", "date"])
    rows = []
    for line in r.text.splitlines():
        f = line.split("|")
        if len(f) == 5 and f[0].isdigit() and f[2] in ("NT 10-K", "NT 10-Q", "UPLOAD"):
            rows.append((int(f[0]), f[2], f[3]))
    return pd.DataFrame(rows, columns=["cik", "form", "date"])


def filings() -> pd.DataFrame:
    hist = pd.read_csv(OUT / "edgar_forms.csv.gz", usecols=["cik", "form", "date"])
    hist = hist[hist["form"].isin(["NT 10-K", "NT 10-Q", "UPLOAD"])]
    today = pd.Timestamp.today()
    cur = pd.Period(today, freq="Q")
    new = [quarter_index(p.year, p.quarter) for p in (cur - 1, cur)]
    d = pd.concat([hist, *new]).drop_duplicates()
    d["date"] = pd.to_datetime(d["date"])
    return d


def tickers() -> dict:
    r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_UA, timeout=60)
    t = pd.DataFrame(json.loads(r.text).values()).drop_duplicates("cik_str")
    return dict(zip(t["cik_str"], t["ticker"]))


def closes(sym: str) -> pd.Series:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=2y&interval=1d"
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).json()["chart"]["result"][0]
        adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
        s = pd.Series(adj, index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float).dropna()
        return s[~s.index.duplicated(keep="last")]
    except (requests.RequestException, KeyError, TypeError, IndexError, ValueError):
        return pd.Series(dtype=float)


def qualifying(d: pd.DataFrame) -> pd.DataFrame:
    """Late notices on or after START that pass the study's rule (ticker and price checked later)."""
    nt = d[d["form"].isin(["NT 10-K", "NT 10-Q"])].sort_values("date")
    prev = nt.groupby("cik")["date"].shift(1)
    nt = nt[prev.isna() | ((nt["date"] - prev).dt.days > 180)]
    nt = nt[nt["date"] >= START]
    up = d[d["form"] == "UPLOAD"][["cik", "date"]].rename(columns={"date": "up"})
    m = nt.merge(up, on="cik", how="inner")
    m = m[(m["up"] < m["date"]) & ((m["date"] - m["up"]).dt.days <= 365)]
    return m.groupby(["cik", "form", "date"], as_index=False)["up"].max()


def entry_of(s: pd.Series, date: pd.Timestamp):
    i = s.index.searchsorted(date + pd.Timedelta(hours=12))
    if i >= len(s) or (s.index[i] - date).days > 7:
        return None
    return i


def update(log: pd.DataFrame, events: pd.DataFrame, tick: dict, px=closes) -> pd.DataFrame:
    have = set(zip(log["cik"].astype(int), pd.to_datetime(log["date"]).dt.strftime("%Y-%m-%d")))
    rows = []
    for r in events.itertuples():
        key = (int(r.cik), r.date.strftime("%Y-%m-%d"))
        if key in have or r.cik not in tick:
            continue
        sym = tick[r.cik]
        s = px(sym.replace(".", "-"))
        i = entry_of(s, r.date)
        if i is None or s.iloc[i] < 1.0:
            continue
        rows.append({"date": key[1], "form": r.form, "cik": int(r.cik), "ticker": sym,
                     "entry": s.index[i].strftime("%Y-%m-%d"), "px": round(float(s.iloc[i]), 4),
                     "letter_date": r.up.strftime("%Y-%m-%d")})
    if rows:
        log = pd.concat([log, pd.DataFrame(rows)], ignore_index=True)
    log = log.reindex(columns=COLS)
    todo = log["r60"].isna()
    if todo.any():
        iwm, spy = px("IWM"), px("SPY")
        for k in log.index[todo]:
            e = pd.Timestamp(log.at[k, "entry"])
            s = px(str(log.at[k, "ticker"]).replace(".", "-"))
            vals = []
            for ser in (s, iwm, spy):
                j = ser.index.searchsorted(e)
                vals.append(ser.iloc[j + H] / ser.iloc[j] - 1 if j < len(ser) and ser.index[j] == e and j + H < len(ser) else None)
            if all(v is not None for v in vals):
                log.loc[k, ["r60", "iwm60", "spy60"]] = vals
                log.at[k, "vs_iwm_60"] = vals[0] - vals[1]
    return log.sort_values("date").reset_index(drop=True)


def write_md(log: pd.DataFrame) -> None:
    done = log.dropna(subset=["vs_iwm_60"])
    lines = ["# Late filing + SEC comment letter: forward log", "",
             "Info only. Companies that file a late-filing notice (NT 10-K/10-Q) within a year of an SEC comment "
             "letter lagged the typical small filer by ~6% over 60 trading days in the 2014-26 hold-out "
             "(reports/wacky_study_5.md). Shorting them needs hard-to-borrow small caps, so this log only checks "
             "whether the pattern keeps working. Negative 'vs IWM' = the idea worked.", "",
             f"Events logged: {len(log)}. Completed 60 days: {len(done)}."
             + (f" Mean stock minus IWM: {done['vs_iwm_60'].mean() * 100:+.1f}%, "
                f"share below IWM: {(done['vs_iwm_60'] < 0).mean() * 100:.0f}%." if len(done) else ""), "",
             "| filed | form | ticker | entry | price | letter | 60d vs IWM |", "|---|---|---|---|---|---|---|"]
    for _, r in log.tail(40).iloc[::-1].iterrows():
        v = "" if pd.isna(r["vs_iwm_60"]) else f"{r['vs_iwm_60'] * 100:+.1f}%"
        lines.append(f"| {r['date']} | {r['form']} | {r['ticker']} | {r['entry']} | {r['px']:.2f} | {r['letter_date']} | {v} |")
    MD.parent.mkdir(parents=True, exist_ok=True)
    MD.write_text("\n".join(lines) + "\n")


def main() -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = pd.read_csv(LOG) if LOG.exists() else pd.DataFrame(columns=COLS)
    log = update(log, qualifying(filings()), tickers())
    log.to_csv(LOG, index=False, float_format="%.5f")
    write_md(log)
    print(MD.read_text())


if __name__ == "__main__":
    main()
