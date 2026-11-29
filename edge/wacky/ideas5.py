"""Batch 5: regulatory filings and government records instead of weather.

EDGAR events use companies that still have a ticker in SEC's current list, so firms that died or were taken over
are missing (survivorship bias: it flatters long ideas and hides the worst outcomes of short ideas). Events are
priced from Yahoo; entry is the first close after the filing date (EDGAR index date = public dissemination)."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H

C = core.C
FUT, RET = H.FUT, H.RET


def events() -> pd.DataFrame:
    e = pd.read_csv(C / "edgar_event_returns.csv.gz", parse_dates=["date", "entry"])
    for h in (20, 60):
        e[f"ex{h}"] = e[f"r{h}"] - e[f"spy{h}"]
    e = e[(e["px"] >= 1.0)]  # skip sub-$1 penny stocks
    # Baseline control: small filers lagged SPY badly after 2014, so any "short a filer" idea looks good vs SPY.
    # Subtract the average excess of every priced filer event that month (one per ticker-month), so an idea has
    # to beat the typical EDGAR filer, not just the index.
    u = e.drop_duplicates(["ticker", "date"]).copy()
    u["mon"] = u["date"].dt.to_period("M")
    u = u.drop_duplicates(["ticker", "mon"])
    e["mon"] = e["date"].dt.to_period("M")
    for h in (20, 60):
        base = u.groupby("mon")[f"ex{h}"].apply(lambda v: v.clip(-1, 3).mean()).rename(f"base{h}")
        e = e.merge(base, left_on="mon", right_index=True, how="left")
        e[f"raw{h}"] = e[f"ex{h}"]
        e[f"ex{h}"] = e[f"ex{h}"].clip(-1, 3) - e[f"base{h}"]
    return e


def event_rows(name: str, x: pd.DataFrame, split: str, sign: int) -> list[dict]:
    """Event-study rows using pre-computed excess returns, clustered by month for the t-stat (events bunch in
    filing seasons), with each event's excess measured against the average excess of all priced filer events that month."""
    out = []
    for h in (20, 60):
        col = f"ex{h}"
        for per, m in (("in-sample", x["date"] < split), ("hold-out", x["date"] >= split)):
            cols = ["date", col] + ([f"raw{h}"] if f"raw{h}" in x else [])
            y = x.loc[m, cols].dropna(subset=[col])
            v = sign * y[col].clip(-1, 3)  # cap extreme penny-stock moves
            mon = v.groupby(y["date"].dt.to_period("M")).mean()
            t = mon.mean() / (mon.std() / np.sqrt(len(mon))) if len(mon) > 5 else np.nan
            out.append({"idea": name, "h": h, "period": per, "n": len(v), "IC": np.nan, "t": t, "n_top": len(v),
                        "top_ex_pct": v.mean() * 100, "median_pct": v.median() * 100,
                        "vs_spy_only_pct": (sign * y[f"raw{h}"].clip(-1, 3)).mean() * 100 if f"raw{h}" in y else np.nan,
                        "top_net_fut_pct": (v.mean() - 4 * FUT) * 100, "top_net_retail_pct": (v.mean() - 4 * RET) * 100})
    return out


def first_in(e: pd.DataFrame, forms, gap_days: int = 365) -> pd.DataFrame:
    x = e[e["form"].isin(forms)].sort_values("date")
    prev = x.groupby("ticker")["date"].shift(1)
    return x[prev.isna() | ((x["date"] - prev).dt.days > gap_days)]


# 1. accounting smoke: late-filing notice + SEC comment letters in the prior year
def late_filers(e: pd.DataFrame) -> pd.DataFrame:
    """First late-filing notice per ticker in 180 days, flagged if SEC sent a comment letter in the prior 365 days."""
    nt = first_in(e, ["NT 10-K", "NT 10-Q"], 180)
    up = e[e["form"] == "UPLOAD"][["ticker", "date"]].rename(columns={"date": "up"})
    m = nt.merge(up, on="ticker", how="left")
    m["recent"] = (m["up"] < m["date"]) & ((m["date"] - m["up"]).dt.days <= 365)
    flag = m.groupby(["ticker", "date"])["recent"].any().rename("letter").reset_index()
    return nt.merge(flag, on=["ticker", "date"])


def smoke() -> list[dict]:
    split = "2014-01-01"
    nt = late_filers(events())
    rows = event_rows("1a Late-filing notice (NT 10-K/10-Q) -> stock vs typical filer (short)", nt, split, -1)
    rows += event_rows("1b ...late filing AND an SEC comment letter in the past year", nt[nt["letter"]], split, -1)
    return rows


def robustness() -> pd.DataFrame:
    """Checks on the two ideas that cleared the bar against the typical-filer baseline."""
    e = events()
    b = late_filers(e)
    b = b[b["letter"]]
    a = first_in(e, ["SC 13D"], 730)
    rows = []
    for name, x, sign in (("1b late filing + comment letter (short)", b, -1), ("2a new 13D stake (long)", a, 1)):
        for lo in (1, 5, 10):
            y = x[x["px"] >= lo]
            for per, m in (("in-sample", y["date"] < "2014-01-01"), ("hold-out", y["date"] >= "2014-01-01")):
                z = y[m]
                yrs = z.groupby(z["date"].dt.year)["ex60"].mean() * sign
                rows.append({"idea": name, "min price $": lo, "period": per, "n": len(z),
                             "60d vs typical filer %": sign * z["ex60"].mean() * 100,
                             "60d vs SPY only %": sign * z["raw60"].clip(-1, 3).mean() * 100,
                             "years right way": f"{int((yrs > 0).sum())}/{len(yrs)}"})
    return pd.DataFrame(rows)


# 2. activist stake in a beaten-down company
def activist() -> list[dict]:
    split = "2014-01-01"
    e = events()
    d = first_in(e, ["SC 13D"], 730)
    rows = event_rows("2a New activist/large stake (13D) -> stock vs typical filer (long)", d, split, 1)
    rows += event_rows("2b ...13D on a stock down 20%+ over the prior 6 months", d[d["prior120"] <= -0.2], split, 1)
    return rows


# 3. shelf registration after a big run-up (company selling stock at the top)
def shelf() -> list[dict]:
    split = "2014-01-01"
    e = events()
    d = first_in(e, ["S-3"], 180)
    rows = event_rows("3a Shelf registration (S-3) -> stock vs typical filer (short)", d, split, -1)
    rows += event_rows("3b ...S-3 after the stock rose 50%+ in 6 months", d[d["prior120"] >= 0.5], split, -1)
    return rows


# 4. going dark
def dark() -> list[dict]:
    split = "2012-01-01"
    d = first_in(events(), ["15-12G", "15-15D"], 3650)
    return event_rows("4 Deregistration (Form 15, going dark) -> stock vs typical filer (short)", d, split, -1)


# 5. IPO-filing waves -> small caps
def ipo_wave() -> list[dict]:
    split = "2010-01-01"
    f = pd.read_csv(C / "edgar_forms.csv.gz", usecols=["form", "date"])
    f = f[f["form"].isin(["S-1", "F-1"])]
    m = f.groupby(pd.to_datetime(f["date"]).dt.to_period("M")).size()
    m.index = m.index.to_timestamp(how="end").normalize()
    an = np.log(m) - np.log(m.shift(1).rolling(24, min_periods=12).mean())
    return H.eval_signal("5 IPO-filing wave (S-1/F-1 count vs past 2 years) -> small caps (IWM) vs SPY (short)", an.dropna(),
                         H.px("IWM"), H.px("SPY"), split, (60, 120), step_days=21, sign=-1)


# 6. defence contract surge
def contracts() -> list[dict]:
    split = "2016-01-01"
    c = pd.read_csv(C / "usaspending_contractors.csv")
    c["m"] = pd.to_datetime(c["month"]) + pd.offsets.MonthEnd(0)
    panel, targets = [], {}
    for t, g in c.groupby("ticker"):
        try:
            targets[t] = H.px(t)
        except FileNotFoundError:
            continue
        s = g.set_index("m")["obligations"].clip(lower=1)
        an = np.log(s) - np.log(s.shift(1).rolling(12, min_periods=6).mean())
        an = an.dropna()
        # DoD contract records are published with a 90-day delay
        panel.append(pd.DataFrame({"date": an.index + pd.Timedelta(days=95), "key": t, "s": an.values}))
    panel = pd.concat(panel)
    return H.eval_panel("6 Federal contract obligations surge (USASpending, 22 contractors) -> stock vs SPY", panel, targets,
                        H.px("SPY"), split, (20, 60), step_days=21, sign=1)


# 7. regulation surge by agency -> the regulated sector
def regulation() -> list[dict]:
    split = "2013-01-01"
    from edge.wacky.fetch5 import AGENCIES
    r = pd.read_csv(C / "fedreg_prorules.csv").dropna()
    r["m"] = pd.to_datetime(r["month"]) + pd.offsets.MonthEnd(0)
    panel, targets = [], {}
    for ag, g in r.groupby("agency"):
        etf = AGENCIES[ag]
        try:
            targets[ag] = H.px(etf)
        except FileNotFoundError:
            continue
        s = g.set_index("m")["proposed_rules"].astype(float)
        an = (np.log1p(s) - np.log1p(s.shift(1).rolling(12, min_periods=6).mean())).dropna()
        panel.append(pd.DataFrame({"date": an.index + pd.Timedelta(days=1), "key": ag, "s": an.values}))
    panel = pd.concat(panel)
    return H.eval_panel("7 Proposed-rule surge at an agency (Federal Register) -> its sector ETF vs SPY (short)", panel, targets,
                        H.px("SPY"), split, (20, 60), step_days=21, sign=-1)


IDEAS = [smoke, activist, shelf, dark, ipo_wave, contracts, regulation]


def run_all() -> pd.DataFrame:
    rows = []
    for f in IDEAS:
        rows += f()
    return pd.DataFrame(rows)
