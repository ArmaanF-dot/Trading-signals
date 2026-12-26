"""Paper log for the bet365 two-goals-up early payout idea (reports/twoup_study.md). Paper only, never a trade instruction.

The rules below were fixed on 26 December 2026, before any logged match, and must not be tuned to the results.
Two kinds of row go in data/settle/twoup_log.csv:
- "before": picks from football-data.co.uk's fixture list, logged before kick-off at the odds shown then.
- "close": the study's own test, repeated on closing odds once a match has been played (dates after START only).
Results come from the season files, which appear a few days after each round. signals/two_up_paper.md is the summary."""
import datetime as dt
import io
from pathlib import Path

import numpy as np
import pandas as pd

from edge.predmkt.fetch import FD, LEAGUES
from edge.predmkt.fetch import get as fd_get
from edge.settle.twoup import next_tick, two_up, value

FIXTURES = "https://www.football-data.co.uk/fixtures.csv"
LOG = Path("data/settle/twoup_log.csv")
MD = Path("signals/two_up_paper.md")
START = "2026-12-26"
MIN_RATIO, MAX_RATIO, MAX_ODDS, MAX_BOOK, COMMISSION = 0.98, 1.03, 5.0, 1.02, 0.02
STAKE = 50
ENOUGH = 400
KEY = ["stage", "date", "home", "away", "side"]
COLS = KEY + ["div", "time", "logged", "back", "lay", "two", "won", "profit"]
SCORES = ["FTHG", "FTAG", "HTHG", "HTAG"]


def season(day: pd.Timestamp) -> str:
    y = day.year if day.month >= 7 else day.year - 1
    return f"{y % 100:02d}{(y + 1) % 100:02d}"


def clean(d: pd.DataFrame) -> pd.DataFrame:
    d = d.dropna(subset=["Div", "Date", "HomeTeam", "AwayTeam"]).copy()
    d["day"] = pd.to_datetime(d["Date"], dayfirst=True)
    d["date"] = d["day"].dt.strftime("%Y-%m-%d")
    d["time"] = d["Time"].fillna("") if "Time" in d else ""
    return d.rename(columns={"HomeTeam": "home", "AwayTeam": "away", "Div": "div"})


def picks(d: pd.DataFrame, stage: str, now: str) -> pd.DataFrame:
    """Sides that meet the fixed rules. Closing odds carry a C in the column name."""
    c = "C" if stage == "close" else ""
    need = [f"B365{c}H", f"B365{c}A", f"BFE{c}H", f"BFE{c}D", f"BFE{c}A"]
    if d.empty or not set(need) <= set(d.columns):
        return pd.DataFrame(columns=COLS)
    o = d[need].apply(pd.to_numeric, errors="coerce")
    book = (1 / o[need[2:]]).sum(axis=1, skipna=False)
    out = []
    for i, s in enumerate("HA"):
        x = d[["div", "date", "time", "home", "away"]].assign(stage=stage, side=s, logged=now, back=o[need[i]], bf=o[f"BFE{c}{s}"])
        x = x[(x.back > 1) & (x.bf > 1) & (x.back <= MAX_ODDS) & book.between(1, MAX_BOOK)]
        x["lay"] = x.bf.map(next_tick)
        r = x.back / x.lay
        out.append(x[(r >= MIN_RATIO) & (r < MAX_RATIO)])
    return pd.concat(out).reindex(columns=COLS)


def settle(log: pd.DataFrame, res: pd.DataFrame) -> pd.DataFrame:
    """Fill profit per £1 for played matches. `two` is the chance the side led by two, worked out from the scores."""
    done = res.dropna(subset=SCORES).drop_duplicates(["date", "home", "away"]).set_index(["date", "home", "away"])
    log = log.copy()
    for i, r in log[log.profit.isna()].iterrows():
        k = (r.date, r.home, r.away)
        if k not in done.index:
            continue
        g = done.loc[k]
        o = "A" if r.side == "H" else "H"
        two = two_up(*(int(g[c]) for c in (f"HT{r.side}G", f"HT{o}G", f"FT{r.side}G", f"FT{o}G")))
        won = g[f"FT{r.side}G"] > g[f"FT{o}G"]
        x = pd.DataFrame({"back": [r.back], "lay": [r.lay], "both": [0.0 if won else two]})
        log.loc[i, ["two", "won", "profit"]] = [round(two, 4), float(won), round(value(x, COMMISSION)[0], 5)]
    return log


def summary(log: pd.DataFrame, today: str) -> str:
    out = ["# Football early payout: paper log", "",
           f"Updated {today}. Paper only. Back at bet365, lay on an exchange, when bet365's odds are at least 98% of the lay odds "
           "(5.0 or lower, 2% commission). Rules fixed on 26 December 2026.", "",
           "| Odds used | Logged | Settled | Both bets paid (expected) | Profit per £1 | Margin of error | Profit at £50 a bet |",
           "|---|---|---|---|---|---|---|"]
    for stage, name in (("close", "Closing odds (main test)"), ("before", "Odds before kick-off")):
        x = log[log.stage == stage]
        s = x[x.profit.notna()]
        if s.empty:
            out.append(f"| {name} | {len(x)} | 0 | - | - | - | - |")
            continue
        both = s.two * (1 - s.won)
        rate = max(both.mean(), 0.0184)
        err = np.sqrt(rate * (1 - rate) * (s.back ** 2).mean() / len(s))
        out.append(f"| {name} | {len(x)} | {len(s)} | {both.sum():.1f} | {s.profit.mean():+.1%} | {err:.1%} | £{s.profit.sum() * STAKE:+.0f} |")
    out += ["", f"Judge it on the main test once {ENOUGH} bets have settled. Before that, luck decides the total. The study's figure to match is +1.9% to +3.2% per £1.", ""]
    up = log[(log.stage == "before") & log.profit.isna() & (log.date >= today)].sort_values(["date", "time"])
    if len(up):
        out += ["## Upcoming paper picks", "", "| Date | Kick-off (UK) | Match | Back | bet365 | Lay |", "|---|---|---|---|---|---|"]
        for r in up.itertuples():
            team = r.home if r.side == "H" else r.away
            out.append(f"| {r.date} | {r.time} | {r.home} v {r.away} | {team} | {r.back:.2f} | {r.lay:.2f} |")
        out.append("")
    out.append("Goal times are not in the free data, so a two-goal lead is estimated from half-time and full-time scores.")
    return "\n".join(out) + "\n"


def read(url: str) -> pd.DataFrame:
    r = fd_get(url)
    if r is None or not r.content.strip():
        return pd.DataFrame()
    return clean(pd.read_csv(io.BytesIO(r.content), encoding="utf-8-sig", on_bad_lines="skip"))


def update(log: pd.DataFrame, fixtures: pd.DataFrame, res: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """now: UK local time without a zone, the same clock as the fixture list."""
    stamp = now.strftime("%Y-%m-%d %H:%M")
    parts = [log]
    if len(fixtures):
        ko = pd.to_datetime(fixtures.date + " " + fixtures.time, errors="coerce")
        parts.append(picks(fixtures[ko > now], "before", stamp))
    if len(res):
        parts.append(picks(res[(res.date > START) & res.FTHG.notna()], "close", stamp))
    parts = [p for p in parts if len(p)]
    if not parts:
        return log
    return settle(pd.concat(parts, ignore_index=True).drop_duplicates(KEY, keep="first").reset_index(drop=True), res)


def main() -> None:
    now = pd.Timestamp.now(tz="Europe/London").tz_localize(None)
    log = pd.read_csv(LOG, dtype={"time": str}) if LOG.exists() else pd.DataFrame(columns=COLS)
    first = pd.Timestamp(START)
    seasons = sorted({season(d) for d in (now, max(first, now - dt.timedelta(days=60)))})
    got = [read(FD.format(season=s, div=div)) for s in seasons for div in LEAGUES]
    got = [g for g in got if len(g)]
    if not got:
        raise RuntimeError("no result files could be read from football-data.co.uk")
    res = pd.concat(got, ignore_index=True)
    fx = read(FIXTURES)
    log = update(log, fx[fx["div"].isin(LEAGUES)] if len(fx) else fx, res, now)
    log.sort_values(KEY).to_csv(LOG, index=False)
    MD.write_text(summary(log, now.strftime("%Y-%m-%d")), encoding="utf-8")
    print(log.groupby("stage").profit.agg(["size", "count", "mean"]) if len(log) else "nothing logged yet")
