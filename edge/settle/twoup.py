"""bet365's "2 Goals Ahead Early Payout" against a Betfair lay, on real closing odds.

bet365 pays a pre-match win bet as soon as the team leads by two. The Betfair lay still runs, so when that team then
fails to win, both bets win. football-data.co.uk has both prices but no goal times, so the chance that a team led by two
is worked out from the half-time and full-time scores, treating every order of goals within a half as equally likely.
Writes data/settle/twoup.csv.gz (fetch) and reports/twoup_results.csv (study)."""
import datetime as dt
import io
from functools import lru_cache

import numpy as np
import pandas as pd

from edge.predmkt.fetch import FD, LEAGUES
from edge.predmkt.fetch import get as fd_get
from edge.settle.fetch import OUT

SEASONS = ("2425", "2526", "2627")
COLS = ["Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HTHG", "HTAG", "B365CH", "B365CA", "BFECH", "BFECD", "BFECA"]
TICKS = ((2, 0.01), (3, 0.02), (4, 0.05), (6, 0.1), (10, 0.2), (20, 0.5), (30, 1), (50, 2), (100, 5))


@lru_cache(None)
def reach(x: int, y: int, h: int, a: int) -> float:
    """Chance a team at x-y goes two ahead at some point, with h goals for and a against still to come in random order."""
    if x - y >= 2:
        return 1.0
    if h + a == 0:
        return 0.0
    up = h / (h + a) * reach(x + 1, y, h - 1, a) if h else 0.0
    return up + (a / (h + a) * reach(x, y + 1, h, a - 1) if a else 0.0)


def two_up(hf: int, ha: int, ff: int, fa: int) -> float:
    first = reach(0, 0, hf, ha)
    return first + (1 - first) * reach(hf, ha, ff - hf, fa - ha)


def next_tick(odds: float) -> float:
    """The lay price: one Betfair price step above the recorded back price."""
    for top, step in TICKS:
        if odds < top:
            return round(odds + step, 2)
    return odds + 10


def fetch() -> None:
    parts = []
    for s in SEASONS:
        for div in LEAGUES:
            r = fd_get(FD.format(season=s, div=div))
            if r is None or not r.content.strip():
                continue
            d = pd.read_csv(io.BytesIO(r.content), encoding="utf-8-sig", on_bad_lines="skip")
            if set(COLS) <= set(d.columns):
                parts.append(d[COLS].assign(season=s))
    OUT.mkdir(parents=True, exist_ok=True)
    pd.concat(parts).dropna().drop_duplicates(["Date", "HomeTeam"]).to_csv(OUT / "twoup.csv.gz", index=False)
    print(f"{dt.date.today()}: {sum(map(len, parts))} matches")


def sides(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for s, o in (("H", "A"), ("A", "H")):
        x = pd.DataFrame({"match": d.HomeTeam + d.Date, "season": d.season, "back": d[f"B365C{s}"], "bf": d[f"BFEC{s}"],
                          "book": 1 / d.BFECH + 1 / d.BFECD + 1 / d.BFECA, "win": d[f"FT{s}G"] > d[f"FT{o}G"]})
        x["two"] = [two_up(*map(int, g)) for g in zip(d[f"HT{s}G"], d[f"HT{o}G"], d[f"FT{s}G"], d[f"FT{o}G"])]
        out.append(x)
    x = pd.concat(out, ignore_index=True)
    x["both"] = x.two * ~x.win
    return x


def value(x: pd.DataFrame, comm: float, both=None) -> pd.Series:
    """Profit per £1 at bet365, laid so a normal win and loss come out equal, plus the early-payout windfall."""
    stake = x.back / (x.lay - comm)
    return stake * (1 - comm) - 1 + (x.both if both is None else both) * x.back


def main() -> None:
    x = sides(pd.read_csv(OUT / "twoup.csv.gz"))
    rate = x.both.mean()
    print(f"{len(x) // 2} matches; led by two {x.two.mean():.2%} of sides, then failed to win {x.both.sum() / x.two.sum():.2%}; both bets win {rate:.2%}")
    x = x[(x.bf > 1) & (x.back > 1) & x.book.between(1, 1.02)].copy()
    x["lay"] = x.bf.map(next_tick)
    x["ratio"] = x.back / x.lay
    x = x[x.ratio < 1.03]
    rows = []
    for lo in (0, 0.96, 0.97, 0.98, 0.99):
        y = x[(x.ratio >= lo) & (x.back <= 5)]
        for comm in (0.02, 0.05):
            v = value(y, comm)
            sd = np.sqrt((y.both * (1 - y.both.mean()) * y.back ** 2).mean())
            rows.append({"bet365_at_least": lo, "commission": comm, "bets": len(y), "share": len(y) / len(x),
                         "usual_cost": value(y, comm, 0).mean(), "both_win": y.both.mean(), "profit_per_pound": v.mean(),
                         "error": sd / np.sqrt(len(y)), "profit_at_average_rate": value(y, comm, rate).mean(),
                         **{f"s{s}": g.mean() for s, g in v.groupby(y.season)}})
    r = pd.DataFrame(rows)
    print(r.round(4).to_string(index=False))
    r.round(5).to_csv("reports/twoup_results.csv", index=False)
