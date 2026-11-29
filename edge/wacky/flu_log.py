"""Weekly forward log of the flu+cold score (PR #70 lead). Info only, never a trade instruction.

Each run (Mondays, after CDC's Friday ILINet release):
  1. refreshes ILINet (Delphi) and CPC daily CONUS heating degree days for this year and last;
  2. computes F for any flu-season epiweek not yet logged (values frozen when first logged);
  3. fills the 5-day return of the basket minus SPY once it has happened.
Writes data/wacky/flu_log.csv and signals/flu_cold.md.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from edge import prices
from edge.wacky import core, flu

LOG = Path("data/wacky/flu_log.csv")
MD = Path("signals/flu_cold.md")
START = pd.Timestamp("2026-10-01")  # forward period starts after the study was written
# fixed from the 2000-2014 in-sample period (reports/wacky_study.md)
U_MU, U_SD, C_MU, C_SD, F_ON = -0.0977, 0.4761, 2.6288, 28.0416, 0.5598
CPC = "https://ftp.cpc.ncep.noaa.gov/htdocs/degree_days/weighted/daily_data/{y}/Population.Heating.txt"
DELPHI = "https://api.delphi.cmu.edu/epidata/fluview/?regions=nat&epiweeks={a}-{b}"
COLS = ["epiweek", "week_end", "entry", "wili", "U", "hdd_anom", "F", "stance", "basket_ret_5d", "spy_ret_5d", "excess_5d"]


def refresh_hdd() -> None:
    parts = []
    for y in (pd.Timestamp.today().year - 1, pd.Timestamp.today().year):
        try:
            t = requests.get(CPC.format(y=y), timeout=60).text
        except requests.RequestException:
            continue
        rows = [line.split("|") for line in t.splitlines() if "|" in line]
        if not rows:
            continue
        conus = [r for r in rows if r[0] == "CONUS"]
        if conus:
            parts.append(pd.Series([float(x) for x in conus[0][1:]], index=pd.to_datetime(rows[0][1:]), name="hdd"))
    if parts:
        s = pd.concat(parts)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        s.to_csv(flu.LIVE_HDD)


def refresh_flu() -> None:
    path = core.C / "flu_nat.csv"
    old = pd.read_csv(path)
    a = int(old["epiweek"].max()) - 300
    try:
        new = pd.DataFrame(requests.get(DELPHI.format(a=a, b=203052), timeout=60).json()["epidata"])
    except (requests.RequestException, ValueError, KeyError):
        return
    new = new[["epiweek", "wili", "num_patients"]]
    m = old.drop(columns=["wili", "num_patients"]).merge(new, on="epiweek", how="outer")
    for c in ("wili", "num_patients"):
        m[c] = m[c].fillna(pd.Series(old.set_index("epiweek")[c].reindex(m["epiweek"]).values, index=m.index))
    # weeks with no first-published value yet: today's value is the first (or first revision) of the newest weeks
    fresh = m["wili_first"].isna() & (m["epiweek"] >= int(old["epiweek"].max()) - 1)
    m.loc[fresh, "wili_first"] = m.loc[fresh, "wili"]  # newest weeks: today's value is the first published one
    m["num_patients"] = m["num_patients"].astype("Int64")
    m[["epiweek", "wili", "num_patients", "wili_first"]].sort_values("epiweek").to_csv(path, index=False)


def score_new(log: pd.DataFrame) -> pd.DataFrame:
    f = flu.weekly_signal()  # uses first-published wILI where available
    f = f[(f["end"] >= START) & ~f["epiweek"].isin(log["epiweek"])]
    rows = []
    for _, r in f.iterrows():
        F = (r["U"] - U_MU) / U_SD + (r["cold"] - C_MU) / C_SD
        rows.append({"epiweek": int(r["epiweek"]), "week_end": r["end"].date().isoformat(),
                     "entry": (r["end"] + pd.Timedelta(days=9)).date().isoformat(), "wili": round(r["wili"], 3),
                     "U": round(r["U"], 3), "hdd_anom": round(r["cold"], 1), "F": round(F, 3),
                     "stance": "flu+cold ON (basket vs SPY)" if F > F_ON else "off"})
    return pd.concat([log, pd.DataFrame(rows, columns=COLS)], ignore_index=True) if rows else log


def basket_closes() -> pd.Series:
    rets = pd.DataFrame({t: prices.fetch_closes(t).pct_change() for t in flu.BASKET})
    return (1 + rets.mean(axis=1, skipna=True)).cumprod()


def fill_returns(log: pd.DataFrame) -> pd.DataFrame:
    need = log["excess_5d"].isna()
    if not need.any():
        return log
    b, spy = basket_closes(), prices.fetch_closes("SPY")
    if b.empty or spy.empty:
        return log
    d = spy.index
    for i in log.index[need]:
        k = d.searchsorted(pd.Timestamp(log.at[i, "entry"]))
        if k + 5 >= len(d):
            continue
        e0, e5 = d[k], d[k + 5]
        br = b.get(e5, np.nan) / b.get(e0, np.nan) - 1
        sr = spy[e5] / spy[e0] - 1
        log.loc[i, ["basket_ret_5d", "spy_ret_5d", "excess_5d"]] = [round(br, 5), round(sr, 5), round(br - sr, 5)]
    return log


def write_md(log: pd.DataFrame) -> None:
    done = log.dropna(subset=["excess_5d"])
    on = done[done["F"] > F_ON]
    lines = ["# Flu + cold forward log", "",
             "Info only. Score F = flu running above normal + colder-than-normal week (US). When F > "
             f"{F_ON:.2f}, the study's basket ({', '.join(flu.BASKET)}) beat SPY by ~0.3% over 5 days on average "
             "(2014-2026 hold-out). Not tradeable at retail costs; this log checks whether it keeps working.", "",
             f"Weeks logged: {len(log)}. Completed: {len(done)}. ON weeks completed: {len(on)}, "
             f"mean 5d excess {on['excess_5d'].mean() * 100:.2f}% " if len(on) else f"Weeks logged: {len(log)}. Completed: {len(done)}.",
             f"Rank IC so far (F vs 5d excess): {done['F'].rank().corr(done['excess_5d'].rank()):.2f}" if len(done) >= 5 else "", "",
             "| epiweek | week end | entry | F | stance | 5d excess |", "|---|---|---|---|---|---|"]
    for _, r in log.tail(30).iloc[::-1].iterrows():
        ex = "" if pd.isna(r["excess_5d"]) else f"{r['excess_5d'] * 100:+.2f}%"
        lines.append(f"| {r['epiweek']} | {r['week_end']} | {r['entry']} | {r['F']:.2f} | {r['stance']} | {ex} |")
    MD.parent.mkdir(parents=True, exist_ok=True)
    MD.write_text("\n".join(lines) + "\n")


def main() -> None:
    refresh_hdd()
    refresh_flu()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = pd.read_csv(LOG) if LOG.exists() else pd.DataFrame(columns=COLS)
    log = fill_returns(score_new(log))
    log.to_csv(LOG, index=False)
    write_md(log)
    print(MD.read_text())
