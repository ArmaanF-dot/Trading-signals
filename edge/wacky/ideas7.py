"""Batch 7: more corporate-event data (8-K item codes, proxy contests, issuer tender offers), consumer-product
recalls (CPSC) and one calendar superstition (Friday the 13th). No weather.

EDGAR-based events are measured against the same-month typical-filer baseline built in batch 5 (events() adds
base20/base60 and mon). Pass bar: in-sample t > 1.5 and hold-out t > 2."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H
from edge.wacky import ideas5
from edge.wacky.fetch5 import _bars
from edge.wacky.ideas6 import pooled_events, rel

C = core.C
SPLIT = "2014-01-01"


def with_baseline(x: pd.DataFrame) -> pd.DataFrame:
    base = ideas5.events()[["mon", "base20", "base60"]].drop_duplicates("mon")
    x = x.copy()
    x["mon"] = x["date"].dt.to_period("M")
    x = x.merge(base, on="mon", how="left")
    for h in (20, 60):
        x[f"raw{h}"] = x[f"ex{h}"] if f"ex{h}" in x else x[f"raw{h}"]
        x[f"ex{h}"] = x[f"raw{h}"].clip(-1, 3) - x[f"base{h}"]
    return x.dropna(subset=["ex20", "ex60"])


def first_per_ticker(ev: pd.DataFrame, gap_days: int) -> pd.DataFrame:
    ev = ev.sort_values("date")
    prev = ev.groupby("ticker")["date"].shift(1)
    return ev[prev.isna() | ((ev["date"] - prev).dt.days > gap_days)]


# 1. 8-K item codes: the first of its kind per company in a year
ITEMS = {"2.05": "costs of an exit or restructuring plan", "2.06": "material impairment",
         "3.01": "notice of delisting / failure to meet a listing rule", "2.04": "triggering event that accelerates debt",
         "1.03": "bankruptcy or receivership"}


def eightk_priced() -> pd.DataFrame:
    k = pd.read_csv(C / "eightk_items.csv.gz", parse_dates=["date"])
    k = k[k["date"] >= "2004-09-01"].sort_values(["ticker", "date"])
    spy = _bars("SPY")
    rows = []
    for tic, g in k.groupby("ticker"):
        s = _bars(tic.replace(".", "-"))
        if len(s) < 130:
            continue
        for code in ITEMS:
            d = g.loc[g["items"].str.contains(code, regex=False), "date"]
            last = None
            for dt in d:
                if last is not None and (dt - last).days <= 365:
                    last = dt
                    continue
                last = dt
                i = s.index.searchsorted(dt + pd.Timedelta(hours=12))
                if i >= len(s) or (s.index[i] - dt).days > 7 or s.iloc[i] < 1 or i + 60 >= len(s):
                    continue
                j = spy.index.searchsorted(s.index[i])
                if j + 60 >= len(spy) or spy.index[j] != s.index[i]:
                    continue
                rows.append({"ticker": tic, "date": dt, "kind": code,
                             "raw20": s.iloc[i + 20] / s.iloc[i] - 1 - (spy.iloc[j + 20] / spy.iloc[j] - 1),
                             "raw60": s.iloc[i + 60] / s.iloc[i] - 1 - (spy.iloc[j + 60] / spy.iloc[j] - 1)})
        # flurry: fifth 8-K with an item code inside 30 days, first in 180 days
        dts = g["date"].reset_index(drop=True)
        last = None
        for n in range(4, len(dts)):
            dt = dts[n]
            if (dt - dts[n - 4]).days <= 30 and (last is None or (dt - last).days > 180):
                last = dt
                i = s.index.searchsorted(dt + pd.Timedelta(hours=12))
                if i >= len(s) or (s.index[i] - dt).days > 7 or s.iloc[i] < 1 or i + 60 >= len(s):
                    continue
                j = spy.index.searchsorted(s.index[i])
                if j + 60 >= len(spy) or spy.index[j] != s.index[i]:
                    continue
                rows.append({"ticker": tic, "date": dt, "kind": "flurry",
                             "raw20": s.iloc[i + 20] / s.iloc[i] - 1 - (spy.iloc[j + 20] / spy.iloc[j] - 1),
                             "raw60": s.iloc[i + 60] / s.iloc[i] - 1 - (spy.iloc[j + 60] / spy.iloc[j] - 1)})
    return with_baseline(pd.DataFrame(rows))


def eightk() -> list[dict]:
    x = eightk_priced()
    rows = []
    for code, label in ITEMS.items():
        rows += ideas5.event_rows(f"1{'abcde'[list(ITEMS).index(code)]} 8-K Item {code} ({label}) -> stock vs typical filer (short)",
                                  x[x["kind"] == code], SPLIT, -1)
    rows += ideas5.event_rows("1f Fifth 8-K in 30 days (flurry of disclosures) -> stock vs typical filer (short)",
                              x[x["kind"] == "flurry"], SPLIT, -1)
    return rows


# 2./3. proxy contests and issuer tender offers
def edgar7() -> pd.DataFrame:
    e = pd.read_csv(C / "edgar_event_returns7.csv.gz", parse_dates=["date", "entry"])
    e = e[e["px"] >= 1.0]
    for h in (20, 60):
        e[f"ex{h}"] = e[f"r{h}"] - e[f"spy{h}"]
    return with_baseline(e)


def corporate_events() -> list[dict]:
    x = edgar7()
    pc = first_per_ticker(x[x["form"].isin(["PREC14A", "DEFC14A"])], 730)
    rows = ideas5.event_rows("2a Proxy contest (dissident proxy materials filed) -> stock vs typical filer (long)", pc, SPLIT, 1)
    rows += ideas5.event_rows("2b ...stock down 20%+ over the prior 6 months", pc[pc["prior120"] <= -0.2], SPLIT, 1)
    to = first_per_ticker(x[x["form"] == "SC TO-I"], 365)
    rows += ideas5.event_rows("3a Issuer tender offer (company buying back its own shares) -> stock vs typical filer (long)", to, SPLIT, 1)
    rows += ideas5.event_rows("3b ...stock down 20%+ over the prior 6 months", to[to["prior120"] <= -0.2], SPLIT, 1)
    return rows


# 4. CPSC consumer-product recalls naming a listed company
def recalls() -> list[dict]:
    r = pd.read_csv(C / "cpsc_recalls.csv", parse_dates=["date"])
    targets = {}
    for t in r["ticker"].unique():
        try:
            targets[t] = rel(t, "SPY")
        except FileNotFoundError:
            pass
    r = r[r["ticker"].isin(targets)].sort_values("date")
    prev = r.groupby("ticker")["date"].shift(1)
    r = r[prev.isna() | ((r["date"] - prev).dt.days > 30)]
    ev = r.rename(columns={"ticker": "key"})
    rows = pooled_events("4a CPSC product recall naming a listed company -> stock vs SPY (short)", ev, targets, SPLIT, (5, 20), -1)
    rows += pooled_events("4b ...recall mentioning a death or serious injury", ev[ev["death"] | ev["injury"]], targets, SPLIT, (5, 20), -1)
    return rows


# 5. Friday the 13th: S&P 500 on the day itself, 1970-2026
def friday13() -> list[dict]:
    p = H.px("^GSPC")
    days = pd.date_range("1970-01-01", p.index[-1], freq="D")
    f13 = days[(days.day == 13) & (days.dayofweek == 4)]
    known = f13 - pd.Timedelta(days=2)  # Wednesday: entry = Thursday close, 1-day return = Thursday to Friday
    rows = H.eval_events("5a Friday the 13th -> S&P 500 over the day (short)", known, p, None, "2000-01-01", horizons=(1,),
                         sign=-1, min_gap_days=3)
    return rows


IDEAS = [eightk, corporate_events, recalls, friday13]


def run_all() -> pd.DataFrame:
    rows = []
    for f in IDEAS:
        try:
            rows += f()
        except FileNotFoundError as e:
            print("skip", f.__name__, e)
    return pd.DataFrame(rows)
