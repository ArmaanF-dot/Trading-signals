"""Batch 6: sport, geek attention, corporate red flags and Treasury plumbing (no weather).

Signals are fixed in advance and only use what was public on the event date; entry is the first close strictly
after it. Pass bar as before: in-sample t > 1.5 and hold-out t > 2."""
import numpy as np
import pandas as pd

from edge.wacky import core
from edge.wacky import harness as H

C = core.C
FUT, RET = H.FUT, H.RET


def rel(a: str, b: str) -> pd.Series:
    """Price relative a/b (so its return is roughly a's excess over b), on a's trading days."""
    pa, pb = H.px(a), H.px(b)
    return (pa / pb.reindex(pa.index).ffill()).dropna()


def pooled_events(name: str, ev: pd.DataFrame, targets: dict, split: str, horizons, sign: int) -> list[dict]:
    """ev: date, key. Each event's forward return on its own target minus that target's average forward return."""
    out = []
    for h in horizons:
        parts = []
        for k, g in ev.groupby("key"):
            t = targets.get(k)
            if t is None or len(t) < 300:
                continue
            fr = core.fwd_ret(t, h)
            ent = H.entry_dates(pd.DatetimeIndex(g["date"]), t.index)
            parts.append(pd.DataFrame({"date": g["date"].values, "ex": sign * (fr.reindex(ent).values - fr.mean())}))
        d = pd.concat(parts).dropna() if parts else pd.DataFrame(columns=["date", "ex"])
        legs = 2
        for per, m in (("in-sample", d["date"] < pd.Timestamp(split)), ("hold-out", d["date"] >= pd.Timestamp(split))):
            x = d.loc[m]
            n = len(x)
            # cluster by week: one tournament day can move several markets together
            wk = x.groupby(pd.to_datetime(x["date"]).dt.to_period("W"))["ex"].mean()
            t = wk.mean() / (wk.std() / np.sqrt(len(wk))) if len(wk) > 3 and wk.std() > 0 else np.nan
            out.append({"idea": name, "h": h, "period": per, "n": n, "IC": np.nan, "t": t, "n_top": n,
                        "top_ex_pct": x["ex"].mean() * 100 if n else np.nan,
                        "top_net_fut_pct": (x["ex"].mean() - 2 * FUT * legs) * 100 if n else np.nan,
                        "top_net_retail_pct": (x["ex"].mean() - 2 * RET * legs) * 100 if n else np.nan})
    return out


# 1. betting-odds surprise -> listed football club vs its home index
def clubs() -> list[dict]:
    f = pd.read_csv(C / "football_clubs.csv", parse_dates=["date"])
    targets = {}
    for tic, idx in f[["ticker", "index"]].drop_duplicates().itertuples(index=False):
        try:
            targets[tic] = rel(tic, idx)
        except FileNotFoundError:
            continue
    panel = f.rename(columns={"ticker": "key", "surprise": "s"})[["date", "key", "s"]]
    rows = H.eval_panel("1a Football result vs bookmaker odds -> listed club vs home index", panel, targets, None,
                        "2014-07-01", (1, 5), step_days=4, sign=1)
    late = f[f["date"].dt.month.isin([3, 4, 5])].rename(columns={"ticker": "key", "surprise": "s"})[["date", "key", "s"]]
    rows += H.eval_panel("1b ...run-in only (Mar-May, when titles, Europe and relegation are decided)", late, targets,
                         None, "2014-07-01", (1, 5), step_days=4, sign=1)
    return rows


# 2. national team defeats at major tournaments -> home stock index (Edmans, Garcia & Norli 2007 out of sample)
def nations() -> list[dict]:
    from edge.wacky.fetch6 import NATIONS
    m = pd.read_csv(C / "intl_tournament_matches.csv", parse_dates=["date"])
    m["edition"] = m["tournament"] + m["date"].dt.year.astype(str)
    m = m.sort_values("date").reset_index(drop=True)
    played = {}
    ko = []
    for r in m.itertuples():
        a, b = played.get((r.edition, r.home_team), 0), played.get((r.edition, r.away_team), 0)
        ko.append(a >= 3 and b >= 3)  # both have finished a 3-game group: a knockout tie
        played[(r.edition, r.home_team)], played[(r.edition, r.away_team)] = a + 1, b + 1
    m["ko"] = ko
    ev = []
    for r in m.itertuples():
        for team, gf, ga in ((r.home_team, r.home_score, r.away_score), (r.away_team, r.away_score, r.home_score)):
            if team in NATIONS:
                ev.append({"date": r.date, "key": team, "lost": gf < ga, "ko": r.ko})
    ev = pd.DataFrame(ev)
    targets = {}
    for team, idx in NATIONS.items():
        try:
            targets[team] = H.px(idx)
        except FileNotFoundError:
            pass
    rows = pooled_events("2a Loss at a World Cup / Euro / Copa America -> home stock index (short)",
                         ev[ev["lost"]], targets, "2008-01-01", (1, 5), -1)
    rows += pooled_events("2b ...knockout-stage loss (team eliminated)", ev[ev["lost"] & ev["ko"]], targets,
                          "2008-01-01", (1, 5), -1)
    return rows


# 3. Hacker News buzz spike, alone and combined with a sharp price run-up -> tech stock vs QQQ (attention reversal)
def hn() -> list[dict]:
    h = pd.read_csv(C / "hn_stories.csv", parse_dates=["date"])
    q = H.px("QQQ")
    panel, panel2, targets = [], [], {}
    weeks = pd.date_range("2007-01-05", pd.Timestamp.today(), freq="W-FRI")
    for tic, g in h.groupby("ticker"):
        try:
            p = H.px(tic)
        except FileNotFoundError:
            continue
        targets[tic] = p
        c = g.set_index("date").resample("W-FRI").size().reindex(weeks, fill_value=0).astype(float)
        buzz = np.log1p(c) - np.log1p(c.shift(1).rolling(26, min_periods=13).mean())
        r5 = (p / p.shift(5)).reindex(weeks, method="ffill") / (q / q.shift(5)).reindex(weeks, method="ffill") - 1
        ok = buzz.notna() & r5.notna() & (weeks >= p.index[0] + pd.Timedelta(days=30))
        panel.append(pd.DataFrame({"date": weeks[ok] + pd.Timedelta(days=1), "key": tic, "s": buzz[ok].values}))
        both = ok & (c > 0)
        panel2.append(pd.DataFrame({"date": weeks[both] + pd.Timedelta(days=1), "key": tic,
                                    "s": (buzz[both].clip(lower=0) * r5[both].clip(lower=0)).values}))
    rows = H.eval_panel("3a Hacker News buzz spike (50+ point stories naming the company) -> stock vs QQQ (short)",
                        pd.concat(panel), targets, q, "2016-01-01", (5, 20), step_days=5, sign=-1)
    rows += H.eval_panel("3b ...buzz spike x stock beat QQQ the same week (hype)", pd.concat(panel2), targets, q,
                         "2016-01-01", (5, 20), step_days=5, sign=-1)
    return rows


# 4. 8-K red flags: restatement warning (Item 4.02), auditor change (4.01) plus an executive exit (5.02)
def eightk_events() -> pd.DataFrame:
    from edge.wacky import ideas5
    from edge.wacky.fetch5 import _bars
    k = pd.read_csv(C / "eightk_items.csv.gz", parse_dates=["date"])
    k = k[k["date"] >= "2004-09-01"]  # 8-K item codes start with the Aug 2004 rule change
    k["i402"] = k["items"].str.contains("4.02")
    k["i401"] = k["items"].str.contains("4.01")
    k["i502"] = k["items"].str.contains("5.02")
    ev = []
    for tic, g in k.groupby("ticker"):
        g = g.sort_values("date")
        e402 = g.loc[g["i402"], "date"]
        e401 = g.loc[g["i401"], "date"]
        d502 = g.loc[g["i502"], "date"]
        for d in e402:
            ev.append((tic, d, "402"))
        for d in e401:
            if ((d502 >= d - pd.Timedelta(days=90)) & (d502 <= d + pd.Timedelta(days=0))).any():
                ev.append((tic, d, "401+502"))
            ev.append((tic, d, "401"))
    ev = pd.DataFrame(ev, columns=["ticker", "date", "kind"]).drop_duplicates()
    spy = _bars("SPY")
    rows = []
    for tic, g in ev.groupby("ticker"):
        s = _bars(tic.replace(".", "-"))
        if len(s) < 130:
            continue
        for r in g.itertuples():
            i = s.index.searchsorted(r.date + pd.Timedelta(hours=12))
            if i >= len(s) or (s.index[i] - r.date).days > 7 or s.iloc[i] < 1 or i + 60 >= len(s):
                continue
            j = spy.index.searchsorted(s.index[i])
            if j + 60 >= len(spy) or spy.index[j] != s.index[i]:
                continue
            rows.append({"ticker": tic, "date": r.date, "kind": r.kind,
                         "raw60": s.iloc[i + 60] / s.iloc[i] - 1 - (spy.iloc[j + 60] / spy.iloc[j] - 1),
                         "raw20": s.iloc[i + 20] / s.iloc[i] - 1 - (spy.iloc[j + 20] / spy.iloc[j] - 1)})
    x = pd.DataFrame(rows)
    base = ideas5.events()[["mon", "base20", "base60"]].drop_duplicates("mon")
    x["mon"] = x["date"].dt.to_period("M")
    x = x.merge(base, on="mon", how="left")
    for h in (20, 60):
        x[f"ex{h}"] = x[f"raw{h}"].clip(-1, 3) - x[f"base{h}"]
    return x.dropna(subset=["ex20", "ex60"])


def eightk() -> list[dict]:
    from edge.wacky.ideas5 import event_rows
    x = eightk_events()
    x = x.sort_values("date")
    rows = event_rows("4a Restatement warning (8-K Item 4.02) -> stock vs typical filer (short)", x[x["kind"] == "402"], "2014-01-01", -1)
    rows += event_rows("4b Auditor change (8-K Item 4.01) -> stock vs typical filer (short)", x[x["kind"] == "401"], "2014-01-01", -1)
    rows += event_rows("4c ...auditor change within 90 days of an executive exit (Item 5.02)", x[x["kind"] == "401+502"], "2014-01-01", -1)
    return rows


# 5. payroll tax withholding growth (Treasury daily statement) as a real-time economy gauge -> small vs large caps
def withheld() -> list[dict]:
    w = pd.read_csv(C / "dts_withheld.csv", parse_dates=["date"]).set_index("date")["withheld"].sort_index()
    s20 = w.rolling(20).sum()
    yoy = np.log(s20 / s20.reindex(s20.index - pd.DateOffset(years=1), method="nearest").values)
    accel = (yoy - yoy.shift(63)).dropna()  # change in YoY growth over the last ~3 months
    m = accel.resample("ME").last().dropna()
    m.index = m.index + pd.Timedelta(days=1)
    rows = H.eval_signal("5a Payroll-tax withholding growth accelerating (Treasury daily statement) -> IWM vs SPY",
                         m, H.px("IWM"), H.px("SPY"), "2015-01-01", (20, 60), step_days=21, sign=1)
    rows += H.eval_signal("5b ...same signal -> S&P 500 (SPY) outright", m, H.px("SPY"), None, "2015-01-01", (20, 60),
                          step_days=21, sign=1)
    return rows


# 6. weak Treasury auction (low bid-to-cover + dealers left holding a lot) -> long bonds
def auctions() -> list[dict]:
    a = pd.read_csv(C / "treasury_auctions.csv", parse_dates=["auction_date"])
    a = a[(a["inflation_index_security"] != "Yes") & a["bid_to_cover_ratio"].notna()]
    a["btc"] = pd.to_numeric(a["bid_to_cover_ratio"], errors="coerce")
    a["dealer"] = pd.to_numeric(a["primary_dealer_accepted"], errors="coerce") / pd.to_numeric(a["total_accepted"], errors="coerce")
    a = a.dropna(subset=["btc", "dealer"]).sort_values("auction_date")
    parts = []
    for term, g in a.groupby("original_security_term"):
        z = lambda s: (s - s.shift(1).rolling(8, min_periods=4).mean()) / s.shift(1).rolling(8, min_periods=4).std()
        g = g.assign(weak=-z(g["btc"]) + z(g["dealer"]))
        parts.append(g)
    a = pd.concat(parts).dropna(subset=["weak"])
    long_end = a[a["original_security_term"].isin(["10-Year", "20-Year", "30-Year"])]
    sig = long_end.groupby("auction_date")["weak"].mean()
    rows = H.eval_signal("6a Weak 10/20/30-year Treasury auction -> TLT (short)", sig, H.px("TLT"), None, "2014-01-01",
                         (1, 5), step_days=7, sign=-1)
    allsig = a.groupby("auction_date")["weak"].mean()
    rows += H.eval_signal("6b ...any note/bond auction -> IEF (short)", allsig, H.px("IEF"), None, "2014-01-01",
                          (1, 5), step_days=3, sign=-1)
    return rows


IDEAS = [clubs, nations, hn, eightk, withheld, auctions]


def run_all() -> pd.DataFrame:
    rows = []
    for f in IDEAS:
        try:
            rows += f()
        except FileNotFoundError as e:
            print("skip", f.__name__, e)
    return pd.DataFrame(rows)
