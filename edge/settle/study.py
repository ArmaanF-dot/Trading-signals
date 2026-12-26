"""Does a rule that pays 50/50 on a cancelled tennis match make longshots worth buying, and what is the UK version?

Part 1: buy a player on Polymarket or Kalshi before the match and hold, under the 50/50 rule.
Part 2: back a player at bet365 and lay the same player on Betfair. bet365 refunds you if your player retires hurt and pays
you if the opponent does; Betfair voids unless a set is complete, then settles on who goes through. The mismatches favour
the backer, so part 2 works out how close the two prices must be for that to pay. Writes reports/settle_results.csv."""
import re

import numpy as np
import pandas as pd

from edge.settle.fetch import OUT

BINS = [0, 0.05, 0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 0.95, 1]
KALSHI_FEE = 0.07
SLAM = r"^(?:Australian Open|Roland Garros|French Open|Wimbledon|US Open)"
ODD_FORMAT = "Next Gen|Junior|Boys|Girls|UTS|Exhib|Laver"


def both_sides(d: pd.DataFrame, price: str) -> pd.DataFrame:
    x = d[d[price].notna()].assign(p=lambda z: z[price], pay=lambda z: z.settled)
    return pd.concat([x, x.assign(p=1 - x.p, pay=1 - x.pay)], ignore_index=True)


def table(x: pd.DataFrame, cost: str = "p") -> pd.DataFrame:
    """Per price band: chance of a 50/50, average payout, and profit per £1 staked, with match-clustered errors
    unnecessary because each match appears once per band (bar those at exactly even)."""
    w = x.get("weight", pd.Series(1.0, x.index))
    x = x.assign(w=w, prof=x.pay / x[cost] - 1, band=pd.cut(x.p, BINS))
    out = []
    for b, g in x.groupby("band", observed=True):
        m = np.average(g.prof, weights=g.w)
        se = np.sqrt((g.w ** 2 * (g.prof - m) ** 2).sum()) / g.w.sum()
        out.append({"band": f"{b.left * 100:.0f}-{b.right * 100:.0f}c", "bets": len(g), "price": np.average(g.p, weights=g.w),
                    "cancelled": np.average(g.pay == 0.5, weights=g.w), "won": np.average(g.pay == 1, weights=g.w),
                    "profit_per_pound": m, "t": m / se if se else np.nan})
    return pd.DataFrame(out)


def sets_won(score: str) -> tuple[int, int]:
    w = [0, 0]
    for a, b in re.findall(r"(\d+)-(\d+)", re.sub(r"\([^)]*\)", "", score)):
        a, b = int(a), int(b)
        if (max(a, b) == 6 and abs(a - b) >= 2) or max(a, b) == 7:
            w[a < b] += 1
    return w[0], w[1]


def retirements(d: pd.DataFrame) -> pd.DataFrame:
    """Played tour and Challenger matches, flagged for ending early, before or after a full set."""
    q = d[d.score.notna() & d["sport"].isin(["atp", "wta"]) & d.settled.isin([0, 1]) & ~d.title.str.contains(ODD_FORMAT)].copy()
    s = q.score.map(sets_won)
    need = np.where((q["sport"] == "atp") & q.title.str.contains(SLAM) & ~q.title.str.contains("Qualif"), 3, 2)
    q["ret"] = s.map(max) < need
    q["pre"] = q.ret & (s.map(sum) == 0)
    q["post"] = q.ret & ~q.pre
    return q


def hedge_ev(ratio: float, p: float, comm: float, own: float, own_post: float, opp_pre: float) -> float:
    """Expected profit per £1 backed at bet365 at ratio x the Betfair lay odds 1/p, with the lay sized to equalise a normal win and loss.
    own: my player retires at any point (bet365 refunds); own_post: after a set (the lay also wins); opp_pre: opponent
    retires before a set is complete (bet365 pays, Betfair voids)."""
    lay = 1 / p
    odds = ratio * lay
    stake = odds / (lay - comm)
    normal = stake * (1 - comm) - 1
    return (1 - own - opp_pre) * normal + opp_pre * (odds - 1) + own_post * stake * (1 - comm)


def breakeven(*args) -> float:
    lo, hi = 0.8, 1.2
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if hedge_ev(mid, *args) > 0 else (mid, hi)
    return hi


def main() -> None:
    poly = pd.read_csv(OUT / "poly_tennis.csv.gz")
    old = poly[(poly.rule == "half") & poly.settled.isin([0, 0.5, 1])]
    print(f"Polymarket, 50/50 rule: {len(old)} matches, {(old.settled == 0.5).sum()} paid 50/50 ({(old.settled == 0.5).mean():.2%}); "
          f"{(poly.rule == 'fair').sum()} already on the fair-price rule, first start {poly[poly.rule == 'fair'].start.min()}")
    res = []
    for col in ("p12", "p2", "p0.5"):
        t = table(both_sides(old, col))
        res.append(t.assign(test=f"Polymarket {col[1:]}h before"))
        print(col, "\n", t.round(4).to_string(index=False))
    x = both_sides(old, "p2")
    for cap in (0.05, 0.1):
        y = x[x.p <= cap]
        print(f"Polymarket 2h, price <= {cap}: {len(y)} bets, cost {y.p.mean():.4f}, pay {y.pay.mean():.4f}, 50/50 {(y.pay == .5).mean():.2%}, "
              f"of which value {0.5 * (y.pay == .5).mean():.4f}, profit on equal contracts {y.pay.mean() / y.p.mean() - 1:.1%}, t {(y.pay - y.p).mean() / (y.pay - y.p).sem():.1f}")
    path = OUT / "kalshi_itf.csv.gz"
    if path.exists():
        k = pd.read_csv(path)
        n = k.weight.sum()
        print(f"Kalshi ITF: {n:.0f} matches, {(k.settled == 0.5).sum()} paid 50c ({(k.settled == 0.5).sum() / n:.2%})")
        k = k[(k.rule == "half") & k.bid.notna()]
        a = k.assign(p=k.ask, pay=k.settled)
        b = k.assign(p=1 - k.bid, pay=1 - k.settled)
        q = pd.concat([a, b])
        q = q[(q.p > 0) & (q.p < 1)]
        q["cost"] = q.p + KALSHI_FEE * q.p * (1 - q.p)
        t = table(q, "cost")
        res.append(t.assign(test="Kalshi ITF at the ask"))
        print(t.round(4).to_string(index=False), "\nmedian spread", (k.ask - k.bid).median())
        for cap in (0.05, 0.1):
            y = q[q.p <= cap]
            print(f"Kalshi ask <= {cap}: {len(y)} bets, 50c on {np.average(y.pay == .5, weights=y.weight):.2%}, won {np.average(y.pay == 1, weights=y.weight):.2%}, "
                  f"cost {np.average(y.cost, weights=y.weight):.4f}, pay {np.average(y.pay, weights=y.weight):.4f}")
    r = retirements(poly)
    print("retired:", r.groupby("sport")[["ret", "pre", "post"]].mean().round(4).to_dict("index"), "n", len(r))
    s = both_sides(r[r["p0.5"].notna()], "p0.5")
    lost = s.pay == 0
    s = s.assign(own=s.ret & lost, own_post=s.post & lost, opp_pre=s.pre & ~lost, band=pd.cut(s.p, [0, 0.2, 0.5, 0.8, 1]))
    rows = []
    for band, g in s.groupby("band", observed=True):
        rates = [g.own.mean(), g.own_post.mean(), g.opp_pre.mean()]
        for comm in (0.02, 0.05):
            rows.append({"band": str(band), "sides": len(g), "commission": comm, "own": rates[0], "own_post": rates[1], "opp_pre": rates[2],
                         "ev_same_odds": hedge_ev(1, g.p.mean(), comm, *rates), "breakeven": breakeven(g.p.mean(), comm, *rates),
                         "ev_bet365_3pct_short": hedge_ev(0.97, g.p.mean(), comm, *rates), "breakeven_no_retirements": breakeven(g.p.mean(), comm, 0, 0, 0)})
    h = pd.DataFrame(rows)
    print(h.round(4).to_string(index=False))
    pd.concat(res).round(5).to_csv("reports/settle_results.csv", index=False)
    h.round(5).to_csv("reports/settle_hedge.csv", index=False)
